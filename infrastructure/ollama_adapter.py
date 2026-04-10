import ollama

from domain.interfaces import StoryGeneratorPort

_SYSTEM_PROMPT = (
    "You are a creative storyteller. Write an engaging, imaginative story "
    "based on the user's prompt. Be vivid and descriptive."
)


class OllamaStoryGenerator(StoryGeneratorPort):
    def generate(self, prompt: str, model: str) -> str:
        response = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return response.message.content
