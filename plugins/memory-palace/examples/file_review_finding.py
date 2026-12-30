"""File one sample review finding, for ``make demo-review-room``."""

from memory_palace.project_palace.capture import capture_pr_review_knowledge

filed = capture_pr_review_knowledge(
    repo_name="demo/app",
    pr_number=7,
    pr_title="Add login",
    findings=[
        {
            "severity": "BLOCKING",
            "category": "security",
            "title": "Hash passwords before storing them",
            "description": "Use argon2 with a salt for each user.",
            "tags": ["auth"],
        }
    ],
    participants=["demo"],
)
print(f"Filed: {', '.join(filed)}")
