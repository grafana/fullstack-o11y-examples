"""Shared database selection, image names, and Alloy composition."""
import json
import os
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = ("python", "go", "nodejs", "java", "ruby")
REPLACEMENTS = ("mysql", "postgres", "both")
ALLOY_IMAGE = "grafana/alloy:v1.22.0@sha256:9acc2529bc1edb7f5b2bd801dd8334ebc80c158e3a9e5526ecd7c9a273d43189"


def selected_services(replacement):
    services = []
    if replacement in ("mysql", "both"):
        services.extend(("products", "checkout"))
    if replacement in ("postgres", "both"):
        services.append("shipping")
    return services


def selected_databases(replacement):
    return ["bookstore" if s == "products" else "shipping"
            for s in selected_services(replacement) if s != "checkout"]


def build_spec(language, service, replacement):
    if service in selected_services(replacement):
        return {"context": str(ROOT / "sqlserver/stacks" / language / "services"),
                "dockerfile": "Dockerfile", "args": {"SERVICE": service}}
    context = ROOT / language / "docker-compose"
    if service == "frontend":
        return {"context": str(context / "frontend"), "dockerfile": "Dockerfile"}
    if language == "java":
        return {"context": str(context / "services" / service), "dockerfile": "Dockerfile"}
    return {"context": str(context / "services"), "dockerfile": f"{service}/Dockerfile"}


def image_name(language, service, registry="", tag="sqlserver"):
    prefix = f"{registry.rstrip('/')}/" if registry else ""
    return f"{prefix}bookstore-{language}/{service}:{tag}"


def database_collectors(replacement):
    template = (ROOT / "sqlserver/alloy/database.alloy").read_text()
    return "\n".join(template.replace("DATABASE_UPPER", database.upper())
                     .replace("DATABASE", database)
                     for database in selected_databases(replacement))


def render_alloy(original, replacement, alloy_config="local"):
    if alloy_config not in ("local", "fleet"):
        raise ValueError("Alloy configuration must be local or fleet")
    mysql = re.search(r"^// ── MySQL .*?$", original, re.MULTILINE)
    postgres = re.search(r"^// ── PostgreSQL .*?$", original, re.MULTILINE)
    if not mysql or not postgres:
        raise ValueError("Expected MySQL and PostgreSQL sections in the base Alloy config")
    header = original[:mysql.start()]
    sections = []
    if replacement == "postgres":
        sections.append(original[mysql.start():postgres.start()])
    if replacement == "mysql":
        sections.append(original[postgres.start():])
    if alloy_config == "fleet":
        bootstrap = (ROOT / "sqlserver/alloy/remotecfg.alloy").read_text()
        sections.append(bootstrap.replace("REPLACEMENT", replacement))
    else:
        sections.append(database_collectors(replacement))
    return header + "\n".join(sections)


def kubernetes_alloy(language, replacement, alloy_config="local"):
    config = (ROOT / language / "k8s/alloy/configmap.yaml").read_text()
    marker = "  config.alloy: |\n"
    if marker not in config:
        raise ValueError("Expected config.alloy block in the base ConfigMap")
    return render_alloy(textwrap.dedent(config.split(marker, 1)[1]), replacement, alloy_config)


def generated_directory(language, replacement, deployment):
    directory = ROOT / ".sqlserver" / language / replacement / deployment
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")
    os.chmod(path, 0o600)
