"""Rebuild the vector index from PostgreSQL.

uv run eke-ops-index                  # recreate the whole collection
uv run eke-ops-index -o org-northstar # resync one organization's documents
"""

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eke-ops-index", description=__doc__.split("\n")[0])
    parser.add_argument("-o", "--organization", help="resync only this organization")
    args = parser.parse_args(argv)

    from eke_ops.api.dependencies import ApplicationServices
    from eke_ops.core.config import settings
    from eke_ops.infrastructure.database.session import create_database

    if not settings.qdrant_url:
        print("Set QDRANT_URL to build the vector index", file=sys.stderr)
        return 2
    engine = create_database(settings.database_url)
    try:
        services = ApplicationServices(settings, engine)
        counts = services.indexer.rebuild(args.organization)
        index = services.vector_index
        print(
            f"Indexed {counts['chunks']} chunks from {counts['documents']} documents "
            f"into {index.collection} with {services.embedder.name}"
        )
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
