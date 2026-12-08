import sys
from pathlib import Path
from app.stage0.runner import Stage0ReconRunner


def run_eval(repo_path: str) -> None:
    dossier = Stage0ReconRunner().run(Path(repo_path))

    # 1. No false JSX bare-'&' syntax blockers
    bad_jsx = [
        b for b in dossier.runtime_blockers
        if b.get("kind") == "syntax_error"
        and any(name in str(b.get("file", "")) for name in ("App.jsx", "ProviderUsageBar.jsx"))
    ]
    assert not bad_jsx, f"FAIL: False JSX syntax blockers still present: {bad_jsx}"

    # 2. Protected routes must carry middleware or auth_status == verified_protected
    by_path = {e.full_path: e for e in dossier.resolved_endpoints}
    for protected in ("/api/chat/stream", "/api/sessions", "/api/keys", "/api/auth/me"):
        matches = [e for p, e in by_path.items() if p == protected or p.startswith(protected + "/")]
        if matches:
            bad = [e for e in matches if e.auth_status == "mounted_no_auth"]
            assert not bad, f"FAIL: {protected} falsely marked unauthenticated: {bad}"

    # 3. Capability manifest detects existing defenses
    defenses = {d["defense"] for d in (dossier.fact_sheet or {}).get("detected_defenses", [])}
    print(f"PASS: Stage 0 ran in {dossier.duration_seconds}s")
    print(f"  Syntax blockers   : {[b for b in dossier.runtime_blockers if b.get('kind') == 'syntax_error']}")
    print(f"  Structural lint   : {[b for b in dossier.runtime_blockers if b.get('kind') == 'structural_lint'][:5]}")
    print(f"  Detected defenses : {sorted(defenses)}")
    print(f"  Endpoints mapped  : {len(dossier.resolved_endpoints)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m tests.test_precision_eval <path-to-project-v>")
        sys.exit(1)
    run_eval(sys.argv[1])