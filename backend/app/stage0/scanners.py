from __future__ import annotations
import json, os, re, subprocess, tempfile
from pathlib import Path
from typing import Literal
from app.schemas.dossier import SecurityFinding

Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]

APP_ROOT = Path(__file__).resolve().parents[3]
TOOLS_DIR = APP_ROOT / "engine" / "tools"
TRIVY_CACHE = APP_ROOT / "tmp" / "trivy-cache"

STATIC_RULES: list[tuple[str, Severity, str, re.Pattern[str]]] = [
    ("SQLI_TEMPLATE", "HIGH", "Possible SQL injection via template literal",
     re.compile(r"\.(?:query|execute|raw)\s*\(\s*`[^`]*(?:SELECT|INSERT|UPDATE|DELETE)[^`]*\$\{", re.I)),
    ("SQLI_CONCAT", "HIGH", "Possible SQL injection via string concatenation",
     re.compile(r"\.(?:query|execute|raw)\s*\(\s*['\"](?:SELECT|INSERT|UPDATE|DELETE)[^'\"]*['\"]\s*\+", re.I)),
    ("JS_EVAL", "HIGH", "Dynamic code execution via eval()/new Function()",
     re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\()")),
    ("REACT_XSS", "MEDIUM", "dangerouslySetInnerHTML usage",
     re.compile(r"dangerouslySetInnerHTML")),
    ("TLS_DISABLED", "HIGH", "TLS certificate verification disabled",
     re.compile(r"rejectUnauthorized\s*:\s*false")),
]

_SEV_MAP: dict[str, Severity] = {
    "CRITICAL": "CRITICAL",
    "HIGH": "HIGH",
    "MEDIUM": "MEDIUM",
    "LOW": "LOW",
    "INFO": "INFO",
}

def _norm_sev(s: str | None) -> Severity:
    return _SEV_MAP.get((s or "MEDIUM").upper(), "MEDIUM")

def run_security_scanners(root: Path, files: list[Path]) -> tuple[list[SecurityFinding], list[str]]:
    findings: list[SecurityFinding] = []
    warnings: list[str] = []

    # 1) Lightweight deterministic JS/TS static rules
    for f in files:
        if f.suffix.lower() not in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            continue
        rel = f.relative_to(root).as_posix()
        for idx, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for rule_id, sev, title, rx in STATIC_RULES:
                if rx.search(line):
                    findings.append(SecurityFinding(
                        tool="static-js-sql", severity=sev, rule_id=rule_id,
                        title=title, file_path=rel, line=idx, detail=line.strip()[:160],
                    ))

    # 2) Gitleaks (hardcoded secrets)
    gitleaks = TOOLS_DIR / "gitleaks.exe"
    if gitleaks.is_file():
        with tempfile.NamedTemporaryFile(dir=str(APP_ROOT / "tmp"), suffix=".json", delete=False) as tf:
            rep_path = Path(tf.name)
        try:
            subprocess.run(
                [str(gitleaks), "detect", "--source", str(root), "--no-git",
                 "--report-format", "json", "--report-path", str(rep_path), "--exit-code", "0"],
                capture_output=True, text=True, timeout=60, check=False,
            )
            if rep_path.is_file() and rep_path.stat().st_size > 0:
                for item in json.loads(rep_path.read_text(encoding="utf-8", errors="ignore")) or []:
                    findings.append(SecurityFinding(
                        tool="gitleaks", severity="HIGH",
                        rule_id=str(item.get("RuleID", "secret")),
                        title=str(item.get("Description", "Hardcoded secret detected")),
                        file_path=str(item.get("File", "")),
                        line=item.get("StartLine"),
                        detail="Redacted secret match (verify and rotate if real).",
                    ))
        except Exception as exc:
            warnings.append(f"Gitleaks failed: {exc}")
        finally:
            rep_path.unlink(missing_ok=True)
    else:
        warnings.append(f"gitleaks.exe not found in {TOOLS_DIR}.")

    # 3) Trivy (CVEs + Dockerfile/IaC misconfigs, cache strictly on D:)
    trivy = TOOLS_DIR / "trivy.exe"
    if trivy.is_file():
        env = os.environ.copy()
        env["TRIVY_CACHE_DIR"] = str(TRIVY_CACHE)
        try:
            proc = subprocess.run(
                [str(trivy), "fs", "--scanners", "vuln,misconfig", "--format", "json", "--quiet", str(root)],
                capture_output=True, text=True, env=env, timeout=120, check=False,
            )
            if proc.stdout.strip().startswith("{"):
                data = json.loads(proc.stdout)
                for res in data.get("Results") or []:
                    target = res.get("Target")
                    for v in res.get("Vulnerabilities") or []:
                        findings.append(SecurityFinding(
                            tool="trivy", severity=_norm_sev(v.get("Severity")),
                            rule_id=str(v.get("VulnerabilityID", "CVE")),
                            title=f"{v.get('PkgName')}@{v.get('InstalledVersion')} -> fix {v.get('FixedVersion') or 'none'}",
                            file_path=target, detail=str(v.get("Title", ""))[:180],
                        ))
                    for m in res.get("Misconfigurations") or []:
                        findings.append(SecurityFinding(
                            tool="trivy", severity=_norm_sev(m.get("Severity")),
                            rule_id=str(m.get("ID", "MISCONFIG")),
                            title=str(m.get("Title", "Misconfiguration")),
                            file_path=target, detail=str(m.get("Message", ""))[:180],
                        ))
        except Exception as exc:
            warnings.append(f"Trivy failed: {exc}")
    else:
        warnings.append(f"trivy.exe not found in {TOOLS_DIR}.")

    return findings, warnings