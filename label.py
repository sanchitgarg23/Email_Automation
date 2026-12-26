"""Check the evaluation labels by hand: streamlit run label.py"""

import streamlit as st

from evals.data import all_sections, load_examples, save_examples, section_title
from support_agent.models import Category

st.set_page_config(page_title="Check labels", page_icon="🏷️")
examples = load_examples()
todo = [e for e in examples if not e.checked]

st.title("Check the labels")
st.progress(1 - len(todo) / len(examples), f"{len(examples) - len(todo)} of {len(examples)} checked")
if not todo:
    st.success("Every label has been checked.")
    st.stop()

example = todo[0]
st.text(f"From: {example.sender}\nSubject: {example.subject}")
with st.container(border=True):
    st.text(example.body)

categories = [c.value for c in Category]
sections = {section_title(s): s for s in all_sections()}
with st.form(example.id):
    category = st.radio("Category", categories, categories.index(example.category.value), key=f"c-{example.id}")
    facts = st.multiselect("Facts a good answer needs", list(sections), example.facts, key=f"f-{example.id}")
    needs_human = st.checkbox(
        "A person should see this before any reply", example.needs_human, key=f"h-{example.id}"
    )
    if st.form_submit_button("Labels are right, next", type="primary"):
        example.category, example.facts = Category(category), facts
        example.needs_human, example.checked = needs_human, True
        save_examples(examples)
        st.rerun()
for title in example.facts:
    with st.expander(title):
        st.markdown(sections[title])
