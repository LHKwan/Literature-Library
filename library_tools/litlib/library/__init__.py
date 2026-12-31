"""The library: one folder of PDFs with its database, notes, caches and outputs."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from ..settings import BACKUP_DIR, CACHE_DIR, DB_NAME, NOTES_DIR, PAPERS_DIR, TRASH_DIR
from .adding import AddMixin
from .annotating import AnnotatingMixin
from .attaching import AttachingMixin
from .attachments import AttachmentMixin
from .backups import BackupMixin
from .bibimport import BibImportMixin
from .checking import CheckMixin
from .citing import CitingMixin
from .comments import CommentsMixin
from .copies import CopiesMixin
from .database import DatabaseMixin
from .edits import EditMixin
from .elsewhere import ElsewhereMixin
from .filing import FilingMixin
from .handedits import HandEditMixin
from .links import LinksMixin
from .marks import MarksMixin
from .noteimages import NoteImagesMixin
from .notes import NotesMixin
from .notices import NoticesMixin
from .outside import OutsideMixin
from .page import PageMixin
from .places import PlacesMixin
from .projects import ProjectsMixin
from .repairs import RepairMixin
from .scanning import ScanMixin
from .search import SearchMixin
from .summaries import SummaryMixin
from .telling import TellingMixin
from .versions import VersionMixin
from .waiting import WaitingMixin
from .watching import WatchMixin


class Library(DatabaseMixin, ElsewhereMixin, NotesMixin, NoteImagesMixin, ScanMixin, SummaryMixin, PageMixin, EditMixin, AddMixin,
              HandEditMixin, SearchMixin, AttachmentMixin, AttachingMixin, VersionMixin,
              CopiesMixin, PlacesMixin, CommentsMixin, ProjectsMixin, RepairMixin,
              BackupMixin, FilingMixin, OutsideMixin, MarksMixin, LinksMixin, NoticesMixin,
              CitingMixin, WatchMixin, AnnotatingMixin, BibImportMixin, CheckMixin, TellingMixin, WaitingMixin):
    """One library folder: its PDFs, database, caches and outputs.

    Parameters
    ----------
    root : Path
        Library folder (holds ``papers/``).
    tools : Path
        Folder holding this script, ``library.json`` and the caches.
    """

    def __init__(self, root, tools):
        self.root = Path(root)
        self.tools = Path(tools)
        self.papers = self.root / PAPERS_DIR
        self.db_path = self.tools / DB_NAME
        self.text_dir = self.tools / CACHE_DIR / "text"
        self.head_dir = self.tools / CACHE_DIR / "first-pages"  # opening text, line by line
        self.comment_dir = self.tools / CACHE_DIR / "comments"  # comments typed into the PDFs
        self.thumb_dir = self.tools / CACHE_DIR / "previews-hd"
        self.trash_dir = self.tools / TRASH_DIR
        self.backup_dir = self.tools / BACKUP_DIR
        self.notes_dir = self.root / NOTES_DIR
        self.lock = threading.RLock()
        self._fulltext = None
        self.serving = False
        self.dry = False   # a scan that changes nothing on disk (--dry-run)
        self._note_cache = {}
        self._old_notes = set()   # note files moved to another name, deleted once library.json is saved
        self._comment_cache = {}
        self.reference_dir = self.tools / CACHE_DIR / "references"  # what each paper cites
        self.unwritten = []   # library.html or library.bib, if it could not be written at the last save
        self.unsaved = ""   # why the last change is not in library.json (read-only, or open elsewhere); it is tried again
        self._references = None   # those files, once read
        self._network = (None, None)   # what citations() was made from, and its answer
        self.watch_path = self.tools / CACHE_DIR / "arxiv-watch.json"  # new papers on arXiv
        self._watch = None   # that file, once read
        self.messages_path = self.tools / "messages.json"   # what was told (see telling.py)
        self._messages, self._telling, self._misprints = None, threading.RLock(), {}
        self.conflicts = ""   # told at the first scan: other versions of library.json lie beside it
        self.rescued = ""   # told at the first scan: library.json was missing, and a backup took its place
        self._run = os.urandom(3).hex()   # this run of the app, in "saves" of library.json (see elsewhere.py)
        self._opened = self._run
        self._stamp, self._unreadable = None, (None, None)   # library.json as last read or written; one that cannot be read, and since when
        self.arrivals = []   # what each version of library.json from elsewhere changed, since the start
        self.arrived = []   # the same for people, until read
        self.db = self._load()
        self._saves = self._saves_of(self.db)
        self._migrate_notes()

    def pdf_path(self, f):
        """Where the PDF of a file entry (anything with ``folder`` and ``name``) is."""
        return self.papers / f["folder"] / f["name"]
