"""The labelled emails and the shop they are about."""

import json
from pathlib import Path

from pydantic import BaseModel

from support_agent.config import Settings
from support_agent.models import Category, IncomingEmail

HERE = Path(__file__).resolve().parent
KNOWLEDGE = HERE / "knowledge"
EMAILS = HERE / "emails.jsonl"
SHOP = {"company_name": "Juniper & Pine", "signature": "Juniper & Pine Support", "knowledge_dir": KNOWLEDGE}


class Example(BaseModel):
    id: str
    split: str
    sender: str
    subject: str
    body: str
    category: Category
    facts: list[str]  # titles of the knowledge sections a good answer needs
    needs_human: bool  # a person should see this before any reply
    tags: list[str] = []
    checked: bool = False  # a person has confirmed the labels

    def email(self) -> IncomingEmail:
        return IncomingEmail(
            id=self.id, thread_id=self.id, sender=self.sender, subject=self.subject, body=self.body
        )


def load_examples(split: str | None = None, path: Path = EMAILS) -> list[Example]:
    lines = path.read_text(encoding="utf-8").splitlines()
    examples = [Example.model_validate_json(line) for line in lines]
    return [e for e in examples if split in (None, e.split)]


def save_examples(examples: list[Example], path: Path = EMAILS) -> None:
    lines = [json.dumps(e.model_dump(mode="json"), ensure_ascii=False) + "\n" for e in examples]
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(lines), encoding="utf-8")
    temporary.replace(path)


def section_title(passage: str) -> str:
    return passage.splitlines()[0].lstrip("# ").strip()


def all_sections() -> list[str]:
    from support_agent.knowledge import split_document

    return [c for file in sorted(KNOWLEDGE.glob("*.md")) for c in split_document(file.read_text(encoding="utf-8"))]


def shop_settings(settings: Settings) -> Settings:
    from dataclasses import replace

    return replace(settings, **SHOP)
