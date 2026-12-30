"""Throughline from the terminal: add a repo, serve the web app's API, save a demo, or ask for a Ripple."""

import argparse
import json
import logging
from pathlib import Path

import uvicorn

from throughline.api import create_app
from throughline.engine import analyse
from throughline.freeze import freeze
from throughline.library import Library, check_is_repo
from throughline.live import Live
from throughline.ripple import find_ripple


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="throughline", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="analyse a git repo on this computer (it is only read)")
    add.add_argument("folder", type=Path)
    serve = commands.add_parser("serve", help="start the API the web app talks to")
    serve.add_argument("--port", type=int, default=8000)
    save = commands.add_parser("freeze", help="save every answer about some repos in one file, for the demo")
    save.add_argument("target", type=Path)
    save.add_argument("repos", nargs="+")
    save.add_argument("--examples", type=Path, help="questions to answer in advance, as JSON; these ask the AI")
    ripple = commands.add_parser("ripple", help="show what a change to one line could affect")
    ripple.add_argument("repo")
    ripple.add_argument("file")
    ripple.add_argument("line", type=int)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING)
    library = Library.default()
    if args.command == "add":
        _add(library, args.folder)
    elif args.command == "serve":
        uvicorn.run(create_app(library, Live()), host="127.0.0.1", port=args.port)
    elif args.command == "freeze":
        examples = json.loads(args.examples.read_text()) if args.examples else []
        freeze(library, args.repos, examples, args.target)
    else:
        _ripple(library, args.repo, args.file, args.line)


def _add(library: Library, folder: Path) -> None:
    folder = folder.resolve()
    try:
        check_is_repo(folder)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print(f"Reading {folder.name}. This can take a minute.", flush=True)
    graph = analyse(folder)
    repo = library.add(folder, graph)
    print(f"Added {repo.id}: {graph['stats']['files']} files in {graph['stats']['seconds']} s")


def _ripple(library: Library, id: str, file: str, line: int) -> None:
    try:
        repo = library.repo(id)
    except KeyError:
        raise SystemExit(f"No repo called {id}. Add it with: throughline add <folder>") from None
    result = find_ripple(repo.root, repo.graph(), file, line)
    print(f"Changing {', '.join(result['targets']) or 'nothing'} ({file}:{line}) could affect:")
    for effect in result["effects"]:
        site, test = effect["site"], " [test]" if effect["test"] else ""
        print(
            f"{effect['distance']:>2}  {site['file']}:{site['line']}{test}  {effect['reason']}  ({effect['confidence']})"
        )
    if not result["complete"]:
        print("There are more; only the first are shown.")


if __name__ == "__main__":
    main()
