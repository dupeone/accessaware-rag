from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_access_grant import DocumentAccessGrant
from app.models.group import Group
from app.models.user import User
from app.models.user_group import UserGroup


def get_or_create_group(db, name: str, description: str) -> Group:
    group = db.query(Group).filter(Group.name == name).first()

    if group is not None:
        return group

    group = Group(name=name, description=description)
    db.add(group)
    db.flush()

    return group


def get_user_by_email(db, email: str) -> User:
    user = db.query(User).filter(User.email == email).first()

    if user is None:
        raise RuntimeError(f"Expected demo user not found: {email}")

    return user


def add_user_to_group(db, user: User, group: Group) -> None:
    existing_membership = (
        db.query(UserGroup)
        .filter(
            UserGroup.user_id == user.id,
            UserGroup.group_id == group.id,
        )
        .first()
    )

    if existing_membership is not None:
        return

    db.add(UserGroup(user_id=user.id, group_id=group.id))


def add_group_grant(db, document: Document, group: Group, grant_type: str = "read") -> None:
    existing_grant = (
        db.query(DocumentAccessGrant)
        .filter(
            DocumentAccessGrant.document_id == document.id,
            DocumentAccessGrant.group_id == group.id,
            DocumentAccessGrant.grant_type == grant_type,
        )
        .first()
    )

    if existing_grant is not None:
        return

    db.add(
        DocumentAccessGrant(
            document_id=document.id,
            group_id=group.id,
            grant_type=grant_type,
        )
    )


def get_demo_documents_by_filenames(db, filenames: list[str]) -> list[Document]:
    documents = (
        db.query(Document)
        .filter(
            Document.source == "demo",
            Document.filename.in_(filenames),
        )
        .all()
    )

    found_filenames = {document.filename for document in documents}
    missing_filenames = sorted(set(filenames) - found_filenames)

    if missing_filenames:
        raise RuntimeError(f"Expected demo documents not found: {missing_filenames}")

    return documents


def main() -> None:
    db = SessionLocal()

    try:
        benefits_reviewers = get_or_create_group(
            db,
            name="benefits-reviewers",
            description="Users allowed to review internal benefits demo documents.",
        )

        northwind_reviewers = get_or_create_group(
            db,
            name="northwind-reviewers",
            description="Users allowed to review restricted Northwind demo documents.",
        )

        internal_user = get_user_by_email(db, "internal.user@example.com")
        restricted_user = get_user_by_email(db, "restricted.user@example.com")

        add_user_to_group(db, internal_user, benefits_reviewers)
        add_user_to_group(db, restricted_user, northwind_reviewers)

        benefits_documents = get_demo_documents_by_filenames(
            db,
            [
                "Benefit_Options.txt",
                "employee_handbook.txt",
                "PerksPlus.txt",
            ],
        )

        northwind_documents = get_demo_documents_by_filenames(
            db,
            [
                "role_library.txt",
                "Northwind_Health_Plus_Benefits_Details.txt",
                "Northwind_Standard_Benefits_Details.txt",
            ],
        )

        for document in benefits_documents:
            add_group_grant(db, document, benefits_reviewers)

        for document in northwind_documents:
            add_group_grant(db, document, northwind_reviewers)

        db.commit()

        print("Seeded demo groups and grants.")
        print(f"- benefits-reviewers group_id={benefits_reviewers.id}")
        print(f"- northwind-reviewers group_id={northwind_reviewers.id}")
        print(f"- benefits documents granted={len(benefits_documents)}")
        print(f"- northwind documents granted={len(northwind_documents)}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
