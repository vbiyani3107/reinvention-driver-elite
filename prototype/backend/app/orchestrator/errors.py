"""Errors the workflows raise for a person to read. The API and the chat turn them into plain replies."""
from __future__ import annotations


class WorkflowError(Exception):
    """Something the person needs to hear in plain words."""


class SaveFailed(WorkflowError):
    """D365 didn't accept a save and everything in it was rolled back. The API answers 503."""
