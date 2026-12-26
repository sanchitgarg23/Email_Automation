"""The model calls the agent needs, and their Groq implementation."""

from typing import Protocol, TypeVar

import groq
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel

from . import prompts
from .config import Settings
from .models import Category, IncomingEmail, ModelError, Reply, Review, SearchPlan, Triage

# Problems with the account or service. They would hit every email, not just this one.
SERVICE_ERRORS = {
    groq.AuthenticationError: "Groq rejected GROQ_API_KEY. Create a new key at https://console.groq.com/keys",
    groq.PermissionDeniedError: "This Groq key is not allowed to use the chosen model.",
    groq.NotFoundError: "Groq does not offer the model set in GROQ_MODEL.",
    groq.RateLimitError: "The Groq usage limit has been reached. Try again later.",
    groq.APIConnectionError: "Could not reach Groq. Check your connection.",
    groq.InternalServerError: "Groq is having problems. Try again later.",
}

T = TypeVar("T", bound=BaseModel)


class SupportModel(Protocol):
    def triage(self, email: IncomingEmail) -> Triage: ...

    def plan_search(self, email: IncomingEmail) -> list[str]: ...

    def write(
        self, email: IncomingEmail, category: Category, facts: list[str], previous: str, feedback: str
    ) -> Reply: ...

    def review(self, email: IncomingEmail, facts: list[str], draft: str) -> Review: ...


def _section(title: str, text: str) -> str:
    return f"## {title}\n{text}"


def _email(email: IncomingEmail) -> str:
    return _section("Customer email", f"From: {email.sender}\nSubject: {email.subject}\n\n{email.body}")


def _facts(facts: list[str]) -> str:
    numbered = [f"[{number}] {fact}" for number, fact in enumerate(facts, 1)]
    return _section("Known facts", "\n\n".join(numbered) or "None found.")


class GroqSupportModel:
    def __init__(self, settings: Settings, chat=None):
        if chat is None:
            if not settings.groq_api_key:
                raise ValueError("GROQ_API_KEY is not set. Add it to your .env file.")
            from langchain_groq import ChatGroq

            chat = ChatGroq(
                model=settings.groq_model,
                api_key=settings.groq_api_key,
                temperature=settings.temperature,
                max_retries=4,
            )
        self._chat = chat
        self._names = {"company": settings.company_name, "signature": settings.signature}

    def _ask(self, instructions: str, content: str, schema: type[T]) -> T:
        parser = PydanticOutputParser(pydantic_object=schema)
        system = instructions.format(**self._names) + "\n\n" + parser.get_format_instructions()
        # Messages are built directly, so braces in an email cannot break a template.
        try:
            answer = self._chat.invoke([SystemMessage(system), HumanMessage(content)])
        except tuple(SERVICE_ERRORS) as error:
            message = next(text for kind, text in SERVICE_ERRORS.items() if isinstance(error, kind))
            raise ModelError(message) from error
        return parser.invoke(answer)

    def triage(self, email):
        return self._ask(prompts.TRIAGE, _email(email), Triage)

    def plan_search(self, email):
        return self._ask(prompts.PLAN_SEARCH, _email(email), SearchPlan).questions

    def write(self, email, category, facts, previous, feedback):
        parts = [_section("Category", category.value), _facts(facts), _email(email)]
        if feedback:
            parts += [_section("Your previous draft", previous), _section("Reviewer feedback", feedback)]
        return self._ask(prompts.WRITE, "\n\n".join(parts), Reply)

    def review(self, email, facts, draft):
        content = "\n\n".join([_facts(facts), _email(email), _section("Draft reply", draft)])
        return self._ask(prompts.REVIEW, content, Review)
