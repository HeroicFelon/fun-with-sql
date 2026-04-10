"""
Story Generator CLI
Usage:
  python main.py generate [--prompt "..."] [--model cogito:latest]
  python main.py list
  python main.py view <story-id>
"""
import argparse
import asyncio
import sys
from uuid import UUID

from application.use_cases import GenerateAndSaveStoryUseCase, RunNERUseCase
from domain.entities import NamedEntity
from infrastructure.database import AsyncSessionLocal, init_db
from infrastructure.ollama_adapter import OllamaStoryGenerator
from infrastructure.repository import AsyncSQLiteStoryRepository
from infrastructure.spacy_adapter import SpacyNERAdapter


def _print_entities(entities: list[NamedEntity]) -> None:
    if not entities:
        return
    by_label: dict[str, list[str]] = {}
    for e in entities:
        by_label.setdefault(e.label, []).append(e.text)
    print(f"\nNamed Entities ({len(entities)}):")
    for label, texts in sorted(by_label.items()):
        unique = list(dict.fromkeys(texts))
        print(f"  {label}: {', '.join(unique)}")


async def cmd_generate(args: argparse.Namespace) -> None:
    prompt: str = args.prompt or input("Enter your story prompt: ").strip()
    if not prompt:
        print("Error: prompt cannot be empty.", file=sys.stderr)
        sys.exit(1)

    print(f"\nGenerating story with model '{args.model}' — please wait...\n")
    async with AsyncSessionLocal() as session:
        repository = AsyncSQLiteStoryRepository(session)
        generator = OllamaStoryGenerator()
        use_case = GenerateAndSaveStoryUseCase(generator, repository)
        try:
            story = await use_case.execute(prompt, model=args.model)
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)

        print("=" * 60)
        print(story.content)
        print("=" * 60)
        print(f"\nSaved. Story ID: {story.id}")

        print("\nRunning NER analysis...")
        try:
            ner = SpacyNERAdapter()
            ner_use_case = RunNERUseCase(ner, repository)
            story = await ner_use_case.execute(story.id)
            _print_entities(story.entities)
        except Exception as exc:
            print(f"Warning: NER analysis failed: {exc}", file=sys.stderr)


async def cmd_list(_args: argparse.Namespace) -> None:
    async with AsyncSessionLocal() as session:
        repository = AsyncSQLiteStoryRepository(session)
        stories = await repository.list_all()

    if not stories:
        print("No stories saved yet.")
        return

    col = "{:<38}  {:<15}  {:<10}  {:<16}  {}"
    print(col.format("ID", "Model", "Status", "Created", "Prompt"))
    print("-" * 110)
    for s in stories:
        preview = s.prompt[:45] + "..." if len(s.prompt) > 45 else s.prompt
        print(col.format(str(s.id), s.model, s.status, s.created_at.strftime("%Y-%m-%d %H:%M"), preview))


async def cmd_view(args: argparse.Namespace) -> None:
    try:
        story_id = UUID(args.id)
    except ValueError:
        print("Error: invalid story ID.", file=sys.stderr)
        sys.exit(1)

    async with AsyncSessionLocal() as session:
        repository = AsyncSQLiteStoryRepository(session)
        story = await repository.get_by_id(story_id)

    if not story:
        print(f"Story '{args.id}' not found.")
        sys.exit(1)

    print(f"\nPrompt : {story.prompt}")
    print(f"Model  : {story.model}")
    print(f"Status : {story.status}")
    print(f"Date   : {story.created_at.strftime('%Y-%m-%d %H:%M')}")
    print(f"ID     : {story.id}")
    print("\n" + "=" * 60)
    print(story.content)
    print("=" * 60)
    _print_entities(story.entities)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Story generator powered by a local Ollama model.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate and save a new story.")
    gen.add_argument("--prompt", "-p", help="The story prompt (interactive if omitted).")
    gen.add_argument("--model", "-m", default="cogito:latest", help="Ollama model name.")
    gen.set_defaults(func=cmd_generate)

    lst = sub.add_parser("list", help="List all saved stories.")
    lst.set_defaults(func=cmd_list)

    view = sub.add_parser("view", help="View a saved story by ID.")
    view.add_argument("id", help="Story UUID.")
    view.set_defaults(func=cmd_view)

    args = parser.parse_args()
    asyncio.run(init_db())
    asyncio.run(args.func(args))


if __name__ == "__main__":
    main()
