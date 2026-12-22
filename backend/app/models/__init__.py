"""ORM models.

`public` holds application data; `evaluation` holds hidden fault configuration and ground truth.
Import them explicitly: re-exporting `evaluation` here would let any module reach hidden data
without tripping the import-boundary rules (context/architecture.md §3).
"""
