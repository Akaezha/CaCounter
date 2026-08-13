from openai import AsyncOpenAI

from Noya.config import NoyaSettings

_shared_client: AsyncOpenAI | None = None
_private_client: AsyncOpenAI | None = None


def get_shared_client(settings: NoyaSettings) -> AsyncOpenAI:
    """Used for the site-generation pipeline: public website data only."""
    global _shared_client
    if _shared_client is None:
        _shared_client = AsyncOpenAI(api_key=settings.openai_key_shared)
    return _shared_client


def get_private_client(settings: NoyaSettings) -> AsyncOpenAI:
    """Reserved for anything touching local disk/file paths or user conversations.

    Not used by the current site->workflow pipeline, but kept separate per the
    project's data-sharing policy: shared-project data may be used by OpenAI for
    training, private-project data never is.
    """
    global _private_client
    if _private_client is None:
        _private_client = AsyncOpenAI(api_key=settings.openai_key_private)
    return _private_client
