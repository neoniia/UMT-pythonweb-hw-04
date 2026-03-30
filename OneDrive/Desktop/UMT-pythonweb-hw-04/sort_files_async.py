import argparse
import asyncio
import logging
import shutil
from pathlib import Path
from typing import Iterable


logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Configure basic logging for the script."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def parse_args() -> argparse.Namespace:
    """Parse and validate command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Асинхронне сортування файлів з вихідної папки "
            "у підпапки цільової папки за розширенням."
        )
    )
    parser.add_argument(
        "source",
        type=str,
        help="Шлях до вихідної папки, з якої будуть читатися файли.",
    )
    parser.add_argument(
        "output",
        type=str,
        help="Шлях до папки призначення, куди будуть копіюватися файли.",
    )

    args = parser.parse_args()

    source_path = Path(args.source).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    # Validate source path.
    if not source_path.exists():
        parser.error(f"Вихідна папка не існує: {source_path}")
    if not source_path.is_dir():
        parser.error(f"Вихідний шлях не є папкою: {source_path}")

    # Validate / prepare output path.
    if output_path.exists() and not output_path.is_dir():
        parser.error(f"Шлях призначення існує і не є папкою: {output_path}")

    args.source = source_path
    args.output = output_path
    return args


def get_extension_folder_name(path: Path) -> str:
    """
    Return folder name based on file extension(s).

    Examples:
        file.txt       -> "txt"
        archive.tar.gz -> "tar.gz"
        file           -> "no_extension"
    """
    if not path.suffixes:
        return "no_extension"

    suffixes = [suffix.lstrip(".") for suffix in path.suffixes]
    return ".".join(suffixes) if suffixes else "no_extension"


async def copy_file(src: Path, dst_root: Path) -> None:
    """
    Asynchronously copy file `src` into a subfolder of `dst_root`
    based on the file extension.
    """
    try:
        if not src.is_file():
            return

        ext_folder_name = get_extension_folder_name(src)
        target_dir = dst_root / ext_folder_name

        # Create subfolder in a thread to avoid blocking the event loop.
        await asyncio.to_thread(target_dir.mkdir, parents=True, exist_ok=True)

        target_path = target_dir / src.name

        logger.info("Копіювання %s -> %s", src, target_path)

        # Copy preserving metadata in a thread pool.
        await asyncio.to_thread(shutil.copy2, src, target_path)

    except Exception as exc:  # noqa: BLE001
        logger.error("Помилка копіювання файлу %s: %s", src, exc)


async def iter_dir(path: Path) -> Iterable[Path]:
    """
    List directory entries asynchronously.

    Path.iterdir() is synchronous, so we run it in a thread.
    """
    try:
        entries = await asyncio.to_thread(list, path.iterdir())
        return entries
    except Exception as exc:  # noqa: BLE001
        logger.error("Помилка читання папки %s: %s", path, exc)
        return []


async def read_folder(src_root: Path, dst_root: Path) -> None:
    """
    Recursively walk `src_root` and schedule asynchronous copy tasks
    into `dst_root`.
    """
    tasks: list[asyncio.Task] = []

    async def _walk(folder: Path) -> None:
        entries = await iter_dir(folder)
        subfolder_tasks: list[asyncio.Task] = []

        for entry in entries:
            if entry.is_dir():
                subfolder_tasks.append(asyncio.create_task(_walk(entry)))
            elif entry.is_file():
                tasks.append(asyncio.create_task(copy_file(entry, dst_root)))

        if subfolder_tasks:
            await asyncio.gather(*subfolder_tasks)

    await _walk(src_root)

    if tasks:
        await asyncio.gather(*tasks)


async def main_async() -> None:
    """Main async entrypoint."""
    setup_logging()
    args = parse_args()

    source: Path = args.source
    output: Path = args.output

    logger.info("Початок сортування файлів.")
    logger.info("Вихідна папка: %s", source)
    logger.info("Папка призначення: %s", output)

    try:
        await read_folder(source, output)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Критична помилка під час обробки: %s", exc)
    else:
        logger.info("Сортування завершено успішно.")


def main() -> None:
    """Sync wrapper for asyncio.run so script can be used as CLI."""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()

