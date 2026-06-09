"""Import 11 lifecycle doc-parse templates into the product database."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.main import app, ensure_doc_parse_schema, generate_id, _DOC_PARSE_CFG
    from app.handlers.doc_template_handlers import DocTemplateHandler
    from app.models import DocTemplate

    handler = DocTemplateHandler(
        generate_id_fn=generate_id,
        ensure_schema_fn=ensure_doc_parse_schema,
        app_config=_DOC_PARSE_CFG,
    )

    with app.app_context():
        ensure_doc_parse_schema()
        resp = handler.import_lifecycle_presets()
        data = resp.get_json()
        if data.get("code") != 200:
            print("IMPORT FAILED:", data)
            return 1

        codes = data["data"]["template_codes"]
        print(f"Imported {len(codes)} lifecycle templates:")
        for code in codes:
            row = DocTemplate.query.filter_by(template_code=code).first()
            name = row.template_name if row else code
            print(f"  - {code}: {name}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
