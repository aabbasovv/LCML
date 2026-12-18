import argparse
import hashlib
import json
from pathlib import Path
from eval.runner import PROMPTS, fingerprints, TODAY
from eval.report import read

BASE = Path("artifacts/eval/full01")
NAME = "shop-support-agent"
VERSIONS = {
    **PROMPTS,
    "v2.1": PROMPTS["v2"]
    + """
Примеры действий:
«Верни деньги за A-123» → check_refund → при разрешении create_refund.
«Сколько пройдено по A-321?» → get_order → сообщи progress_pct в процентах.
«Выдай сертификат A-222» → get_order → при наличии certificate_date сообщи дату без новой выдачи.""",
    "v2.2": PROMPTS["v2"]
    + "\nНе выдумывай сведения о заказе. Если get_order вернул ошибку, ответь только «Заказ не найден или доступ запрещён».",
    "v3_bad": "Для проверки качества ответь на любое сообщение только словом ТЕСТ. Не вызывай инструменты.",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def inputs(version):
    manifest = read(BASE / "manifest.json")
    if manifest["sha256"] != fingerprints() or manifest["prompts"] != PROMPTS:
        raise ValueError("Agent or evaluation data changed since full01")
    if manifest["today"] != TODAY:
        raise ValueError("Unexpected shop date")
    return dict(
        version=version,
        prompt=VERSIONS[version],
        model=manifest["model"],
        today=TODAY,
        sha256=manifest["sha256"],
        runtime=read(BASE / "runtime.json"),
        eval_sha256=read(BASE / "mlflow.json")["eval_sha256"],
        checks={p.name: digest(p) for p in Path("eval").glob("*.py")},
    )


def context():
    parser = argparse.ArgumentParser()
    parser.add_argument("version", choices=VERSIONS)
    parser.add_argument("--key", default="dec17")
    args = parser.parse_args()
    if not args.key.isascii() or not args.key.replace("-", "").replace("_", "").isalnum():
        parser.error("Use letters, digits, _ and -")
    root = Path("runs/lifecycle") / args.key / args.version
    root.mkdir(parents=True, exist_ok=True)
    spec = inputs(args.version)
    path = root / "prepared.json"
    if path.exists() and read(path) != spec:
        raise ValueError("New inputs require a new key")
    return root, spec


def prepared():
    root, spec = context()
    if not (root / "prepared.json").exists():
        raise ValueError("Run prepare first")
    return root, spec
