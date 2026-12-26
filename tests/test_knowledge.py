from support_agent.config import ROOT
from support_agent.knowledge import MAX_CHUNK_CHARS, KnowledgeBase, split_document

from .conftest import fake_embed


def test_indexing_twice_adds_no_duplicates(tmp_path, settings):
    knowledge = KnowledgeBase(tmp_path / "index", fake_embed)
    assert knowledge.sync(settings.knowledge_dir) == knowledge.sync(settings.knowledge_dir) == 2
    texts = [passage.text for passage in knowledge.search("pro", 10)]
    assert len(texts) == len(set(texts)) == 2


def test_edited_facts_replace_the_old_ones(tmp_path, settings):
    knowledge = KnowledgeBase(tmp_path / "index", fake_embed)
    knowledge.sync(settings.knowledge_dir)
    (settings.knowledge_dir / "facts.txt").write_text("Plans\n\nPro costs $120 a month.")
    knowledge.sync(settings.knowledge_dir)
    assert [p.text for p in knowledge.search("pro", 10)] == ["Plans\n\nPro costs $120 a month."]


def test_every_price_stays_with_its_plan():
    chunks = split_document((ROOT / "data" / "agency.txt").read_text())
    for plan, price in [("Starter Plan", "$49/month"), ("Pro Plan", "$99/month")]:
        assert any(plan in chunk and price in chunk for chunk in chunks)


def test_long_sections_are_split_and_keep_their_title():
    chunks = split_document("Title\n\n" + "\n\n".join(["word " * 60] * 6))
    assert len(chunks) > 1
    assert all(c.startswith("Title") and len(c) <= MAX_CHUNK_CHARS + 20 for c in chunks)
