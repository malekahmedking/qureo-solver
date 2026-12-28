"""Import the user's legacy QUREO question bank from a local HTML export.

The HTML and its educational content stay outside the public repository. Run this
script against a private copy on a trusted machine or a private host volume.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg

from learning_engine import normalize_question


def extract_legacy_bank(html: str) -> list:
    marker = "const QUREO_DB"
    marker_pos = html.find(marker)
    if marker_pos < 0:
        raise ValueError("لم يتم العثور على QUREO_DB داخل الملف.")
    array_start = html.find("[", html.find("=", marker_pos))
    if array_start < 0:
        raise ValueError("بنية بنك الأسئلة غير صالحة.")

    depth = 0
    in_string = False
    escaped = False
    array_end = None
    for index in range(array_start, len(html)):
        char = html[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        else:
            if char == '"':
                in_string = True
            elif char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    array_end = index + 1
                    break
    if array_end is None:
        raise ValueError("بنك الأسئلة داخل الملف غير مكتمل.")
    data = json.loads(html[array_start:array_end])
    if not isinstance(data, list):
        raise ValueError("تنسيق بنك الأسئلة غير صحيح.")
    return data


def flatten_parts(parts) -> str:
    if not isinstance(parts, list):
        parts = [parts]
    output = []
    for part in parts:
        if isinstance(part, dict):
            value = part.get("c")
            if value is not None:
                output.append(str(value))
        elif part is not None:
            text = str(part).strip()
            if text:
                output.append(text)
    return "\n".join(output).strip()


def import_bank(html_path: Path, year_code: str, subject_name: str) -> dict:
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required.")
    records = extract_legacy_bank(html_path.read_text(encoding="utf-8"))
    counts = {"source_records": len(records), "imported": 0, "missing_answers": 0,
              "missing_chapters": 0, "duplicates": 0}

    with psycopg.connect(database_url.replace("postgres://", "postgresql://", 1)) as conn:
        year = conn.execute(
            "SELECT id FROM curriculum_years WHERE code=%s AND is_active",
            (year_code,)
        ).fetchone()
        if not year:
            raise ValueError("كود السنة الدراسية غير موجود.")
        subject = conn.execute(
            """SELECT id FROM curriculum_subjects
               WHERE curriculum_year_id=%s AND name=%s AND is_active""",
            (year[0], subject_name)
        ).fetchone()
        if not subject:
            raise ValueError("المادة غير موجودة داخل السنة المحددة.")
        chapters = {
            row[1]: row[0] for row in conn.execute(
                """SELECT id, chapter_number FROM curriculum_chapters
                   WHERE subject_id=%s AND is_active""",
                (subject[0],)
            ).fetchall()
        }

        for record in records:
            chapter_id = chapters.get(int(record.get("c", 0)))
            if not chapter_id:
                counts["missing_chapters"] += 1
                continue
            question = flatten_parts(record.get("q", []))
            answer = flatten_parts(record.get("a", []))
            normalized = normalize_question(question)
            if not answer:
                counts["missing_answers"] += 1
                continue
            if not normalized:
                counts["missing_answers"] += 1
                continue
            metadata = {
                "lesson": record.get("l", ""),
                "question_number": record.get("n", ""),
                "options": record.get("o", []),
            }
            result = conn.execute(
                """INSERT INTO question_bank
                   (chapter_id,question_text,normalized_question,answer_text,explanation,
                    status,source,model_name,metadata)
                   VALUES (%s,%s,%s,%s,'','verified','import','legacy-html',%s::jsonb)
                   ON CONFLICT (chapter_id,normalized_question) DO NOTHING
                   RETURNING id""",
                (chapter_id, question, normalized, answer, json.dumps(metadata, ensure_ascii=False))
            ).fetchone()
            if result:
                counts["imported"] += 1
            else:
                counts["duplicates"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description="Import legacy QUREO bank into PostgreSQL.")
    parser.add_argument("html_file", type=Path)
    parser.add_argument("--year-code", required=True)
    parser.add_argument("--subject", required=True)
    args = parser.parse_args()
    result = import_bank(args.html_file, args.year_code, args.subject)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
