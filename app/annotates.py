from typing import Annotated
from fastapi import Path


TaskIdPath = Annotated[
    int,
    Path(
        gt=0,
        title="Task ID",
        description="Unique positive integer identifier of the task",
    ),
]
ProjectIdPath = Annotated[
    int,
    Path(
        gt=0,
        title="Project ID",
        description="Unique positive integer identifier of the project",
    ),
]
AttachmentIdPath = Annotated[
    int,
    Path(gt=0, title="Attachment ID"),
]
