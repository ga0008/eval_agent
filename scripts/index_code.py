#!/usr/bin/env python3
"""코드 구조 추출: callgraph.json, code_index.json. 사용: index_code.py <src 폴더> <작업 폴더>"""
import ast, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRY_IMPORTS = {"streamlit", "gradio", "fastapi", "flask"}
BINARY_EXT = {".pkl", ".pickle", ".bin", ".pt", ".npy", ".faiss", ".parquet", ".db", ".sqlite"}
SIGNALS = {
    "vectordb": r"\b(Chroma|FAISS|PGVector|Pinecone|Qdrant|Milvus|Weaviate|chromadb|faiss)\b",
    "mcp": r"\b(FastMCP|mcp)\b",
    "multimodal": r"(image_url|base64|PIL|whisper|b64encode|vision)",
    "testing": r"(pytest|unittest|def test_)",
    "memory": r"(MemorySaver|checkpointer|ConversationBufferMemory|SqliteSaver|chat_history|memory)",
    "temperature": r"temperature",
    "structured_output": r"(with_structured_output|JsonOutputParser|PydanticOutputParser|response_format)",
}


def py_files(src):
    skip = {"venv", ".venv", "site-packages", "__pycache__", ".git", "node_modules"}
    return [p for p in src.rglob("*.py") if not (set(p.relative_to(src).parts) & skip)]


def parse(p):
    try:
        return ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return None


def call_name(n):
    f = n.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return None


def str_args(n):
    out = []
    for a in n.args + [k.value for k in n.keywords]:
        out.append(a.id if isinstance(a, ast.Name) else a.value if isinstance(a, ast.Constant) and isinstance(a.value, (str, int, float)) else ast.unparse(a)[:60])
    return out


def main(src, work):
    src, work = Path(src), Path(work)
    files = py_files(src)
    rel = lambda p: str(p.relative_to(src))
    trees = {p: parse(p) for p in files}
    bad = [rel(p) for p, t in trees.items() if t is None]
    good = [p for p in files if trees[p] is not None]

    # pyan
    edges, pyan_err = [], None
    if good:
        try:
            r = subprocess.run([str(ROOT / ".venv/bin/pyan3"), *map(str, good), "--uses", "--no-defines", "--dot", "--root", str(src)],
                               capture_output=True, text=True, timeout=180)
            for m in re.finditer(r'"([^"]+)"\s*->\s*"([^"]+)"', r.stdout):
                edges.append([m.group(1), m.group(2)])
            if r.returncode != 0 and not edges:
                pyan_err = r.stderr[-300:]
        except Exception as e:
            pyan_err = str(e)
    (work / "callgraph.json").write_text(json.dumps({"edges": edges, "excluded_files": bad, "error": pyan_err}, ensure_ascii=False), encoding="utf-8")

    # 진입점
    entries = []
    for p in good:
        t = trees[p]; text = p.read_text(encoding="utf-8", errors="replace")
        imps = {a.name.split(".")[0] for n in ast.walk(t) if isinstance(n, ast.Import) for a in n.names} | \
               {(n.module or "").split(".")[0] for n in ast.walk(t) if isinstance(n, ast.ImportFrom)}
        if imps & ENTRY_IMPORTS or '__name__ == "__main__"' in text or "__name__ == '__main__'" in text:
            entries.append(rel(p))
    # 도달 가능 파일 (import 따라가기, 프로젝트 내부)
    stems = {p.stem: p for p in good}
    reach, stack = set(), [src / e for e in entries]
    while stack:
        p = stack.pop()
        if p in reach or p not in trees or trees[p] is None:
            continue
        reach.add(p)
        for n in ast.walk(trees[p]):
            mods = []
            if isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods = [n.module or ""] + [a.name for a in n.names]
            for m in mods:
                s = m.split(".")[-1]
                if s in stems:
                    stack.append(stems[s])
    # 도달 가능 함수: callgraph 노드 이름은 모듈.함수 형태
    reach_mods = {p.stem for p in reach}
    funcs = []
    for p in good:
        for n in ast.walk(trees[p]):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append({"file": rel(p), "name": n.name, "line": n.lineno, "file_reachable": p in reach})
    called = {b.split(".")[-1] for a, b in edges}
    for f in funcs:
        f["called_in_callgraph"] = f["name"] in called
        f["reachable"] = f["file_reachable"] and f["called_in_callgraph"] or f["name"] in ("main",)

    # 추출
    lg, tools, llm, sig, trys, others = [], [], [], {k: [] for k in SIGNALS}, [], []
    for p in good:
        t = trees[p]; text = p.read_text(encoding="utf-8", errors="replace"); lines = text.splitlines()
        for n in ast.walk(t):
            if isinstance(n, ast.Call):
                nm = call_name(n)
                if nm in ("StateGraph", "add_node", "add_edge", "add_conditional_edges", "set_entry_point", "compile", "set_finish_point"):
                    lg.append({"file": rel(p), "line": n.lineno, "call": nm, "args": str_args(n)})
                if nm in ("Tool", "StructuredTool", "bind_tools", "create_react_agent"):
                    tools.append({"file": rel(p), "line": n.lineno, "kind": nm})
                if nm and (nm.startswith("Chat") or nm in ("OpenAI", "Anthropic", "AzureChatOpenAI")):
                    llm.append({"file": rel(p), "line": n.lineno, "kind": f"create:{nm}", "reachable": p in reach})
                if nm in ("invoke", "ainvoke", "stream", "batch", "astream"):
                    llm.append({"file": rel(p), "line": n.lineno, "kind": nm, "reachable": p in reach})
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    dn = ast.unparse(d)
                    if dn.split("(")[0].endswith("tool"):
                        tools.append({"file": rel(p), "line": n.lineno, "kind": "@tool", "name": n.name})
            if isinstance(n, ast.Try):
                trys.append({"file": rel(p), "line": n.lineno})
        for k, pat in SIGNALS.items():
            for i, ln in enumerate(lines, 1):
                if re.search(pat, ln):
                    sig[k].append({"file": rel(p), "line": i})
                    if len(sig[k]) >= 15:
                        break
    sig = {k: v for k, v in sig.items() if v}
    # 참조 비코드 파일
    refs = []
    nonpy = [q for q in src.rglob("*") if q.is_file() and q.suffix != ".py" and q.name.lower() != "readme.md"
             and not (set(q.relative_to(src).parts) & {"venv", ".venv", "__pycache__", ".git"})]
    names = {q.name: q for q in nonpy}
    for p in reach:
        for n in ast.walk(trees[p]):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                for nm, q in names.items():
                    if nm in n.value:
                        refs.append({"path": rel(q), "referenced_at": f"{rel(p)}:{n.lineno}", "binary": q.suffix.lower() in BINARY_EXT})
    other_files = [{"path": rel(q), "size": q.stat().st_size, "binary": q.suffix.lower() in BINARY_EXT} for q in nonpy][:200]
    idx = {"entry_points": entries, "reachable_files": sorted(rel(p) for p in reach), "functions": funcs,
           "langgraph": lg, "tools": tools, "llm_calls": llm, "referenced_files": refs, "other_files": other_files,
           "signals": sig, "try_except": trys[:50], "syntax_error_files": bad,
           "note": "reachable:false 는 도구가 못 찾았다는 뜻일 뿐 최종 판단은 code-analyst"}
    (work / "code_index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"entries": entries, "py": len(good), "edges": len(edges), "bad": bad}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
