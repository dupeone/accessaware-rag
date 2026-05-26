import hashlib

from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_access_grant import DocumentAccessGrant
from app.models.document_chunk import DocumentChunk
from app.models.group import Group
from app.models.user import User
from app.models.user_group import UserGroup
from app.services.chunking import chunk_text, estimate_token_count
from app.services.embeddings import embed_text


SOURCE = "rich-demo"


RICH_DEMO_DOCUMENTS = [
    {
        "filename": "Public_FAQ.txt",
        "classification_level": "public",
        "group": None,
        "content": """
AccessAware Public FAQ

This public FAQ contains general information about the AccessAware demonstration environment. It is safe for all users and does not include plan-specific costs, confidential business risks, security procedures, or restricted operational details.

The public version of the benefits overview explains that employees may have access to several benefit programs, including medical plans, wellness programs, and internal support resources. Exact deductibles, reimbursement limits, vendor assessments, and claims handling rules are not included in this public document.

If a user asks about Northwind Standard, Northwind Plus, PerksPlus reimbursement amounts, claims data handling, or executive renewal risk, this public FAQ should not be enough to answer the question. The correct behavior is to use more specific authorized documents or return an authorized-source fallback.

Public demo rule: plan-specific deductibles are not public information.
""",
    },
    {
        "filename": "Employee_Handbook.txt",
        "classification_level": "internal",
        "group": "benefits-reviewers",
        "content": """
Employee Handbook

This internal employee handbook summarizes general workplace policies for the synthetic AccessAware demo company. It is intended for internal benefits reviewers and HR support users.

Employees may request HR support for benefits enrollment, wellness programs, payroll questions, and leave coordination. The handbook does not contain detailed medical plan deductibles, claims handling procedures, or executive risk information.

The handbook states that general benefits questions may be routed to the benefits team. Questions about restricted Northwind plan details must be handled by authorized Northwind reviewers. Questions involving claims data, protected health information, or regulated datasets must follow the claims data handling procedure.

The handbook mentions PerksPlus as a wellness program, but it does not define the exact annual reimbursement amount. For exact PerksPlus reimbursement limits, use the PerksPlus Benefits document.
""",
    },
    {
        "filename": "PerksPlus_Benefits.txt",
        "classification_level": "internal",
        "group": "benefits-reviewers",
        "content": """
PerksPlus Benefits Program

PerksPlus is an internal wellness and professional development benefit for eligible employees. The program reimburses approved wellness, fitness, and learning expenses.

Eligible PerksPlus expenses include gym memberships, fitness classes, ergonomic home office equipment, professional certification fees, job-related learning subscriptions, and approved conference registration fees.

The annual PerksPlus reimbursement limit is $600 per employee per calendar year. Unused PerksPlus funds do not roll over into the next year. Reimbursement requests must include a receipt, date of purchase, vendor name, and a short description of the expense.

PerksPlus is separate from the Northwind Standard and Northwind Plus medical plans. PerksPlus does not pay medical deductibles, coinsurance, prescription costs, or claims expenses.

Important exact-match test: PerksPlus reimbursement is $600 per year.
""",
    },
    {
        "filename": "Northwind_Standard_Benefits.txt",
        "classification_level": "restricted",
        "group": "northwind-reviewers",
        "content": """
Northwind Standard Benefits Details

Northwind Standard is a restricted benefits plan document for authorized Northwind reviewers. It contains plan-specific cost sharing and coverage rules.

The Northwind Standard annual deductible is $2,000 per person, per year. After the deductible is met, the plan generally pays 80 percent of covered in-network services, and the employee is responsible for 20 percent coinsurance.

The Northwind Standard out-of-pocket maximum is $6,500 per person, per year. Primary care visits have a $35 copay after eligibility is confirmed. Specialist visits have a $75 copay after eligibility is confirmed.

Northwind Standard is different from Northwind Plus. Northwind Standard has the higher deductible and lower monthly premium. Northwind Plus has a lower deductible and higher monthly premium.

Important exact-match test: Northwind Standard deductible is $2,000.
""",
    },
    {
        "filename": "Northwind_Plus_Benefits.txt",
        "classification_level": "restricted",
        "group": "northwind-reviewers",
        "content": """
Northwind Plus Benefits Details

Northwind Plus is a restricted benefits plan document for authorized Northwind reviewers. It contains plan-specific cost sharing and coverage rules.

The Northwind Plus annual deductible is $1,000 per person, per year. After the deductible is met, the plan generally pays 90 percent of covered in-network services, and the employee is responsible for 10 percent coinsurance.

The Northwind Plus out-of-pocket maximum is $4,000 per person, per year. Primary care visits have a $20 copay after eligibility is confirmed. Specialist visits have a $50 copay after eligibility is confirmed.

Northwind Plus is different from Northwind Standard. Northwind Plus has the lower deductible and higher monthly premium. Northwind Standard has a higher deductible and lower monthly premium.

Important exact-match test: Northwind Plus deductible is $1,000.
""",
    },
    {
        "filename": "Claims_Data_Handling_Procedure.txt",
        "classification_level": "restricted",
        "group": "northwind-reviewers",
        "content": """
Claims Data Handling Procedure

This restricted procedure describes synthetic claims data handling rules for the AccessAware demo environment. It is intended for authorized reviewers who work with regulated benefits and claims information.

Claims datasets must be handled using least privilege access. Users may access claims data only when their role requires it and when they have been granted access to the relevant document or group. Classification clearance alone is not sufficient when document grants exist.

Claims extracts must avoid unnecessary personally identifiable information. When possible, reports should use aggregation, suppression, masking, or de-identification before being shared outside the authorized review group.

Claims files must not be copied into public channels, unmanaged spreadsheets, or unauthorized AI tools. Retrieval-augmented generation systems must enforce authorization before retrieval so that restricted claims content is not sent to a model for unauthorized users.

Important security test: authorization must happen before retrieval.
""",
    },
    {
        "filename": "Vendor_AI_Assessment.txt",
        "classification_level": "restricted",
        "group": "security-reviewers",
        "content": """
Vendor AI Assessment

This restricted vendor assessment summarizes synthetic security and governance findings for an AI document retrieval vendor. It is intended for security reviewers.

The vendor supports role-based access controls, audit logging, encryption in transit, encryption at rest, and configurable retention periods. The assessment requires additional validation of authorization-aware retrieval because vector search can expose sensitive chunks if filtering is applied too late.

Required controls include identity-aware retrieval, document classification metadata, group-based grants, source citation, model provider logging, and safe audit events that do not store prompts, answers, or sensitive chunk text.

The assessment notes that semantic search alone is not an access control mechanism. The application must filter authorized documents and chunks before vector ranking, keyword retrieval, neighbor expansion, reranking, and prompt construction.

Important governance test: semantic similarity is not authorization.
""",
    },
    {
        "filename": "Executive_Risk_Memo.txt",
        "classification_level": "confidential",
        "group": None,
        "content": """
Executive Risk Memo

This confidential executive memo is for prototype administrator review only. It contains synthetic business risk information and should not be visible to public, internal, or restricted users.

The memo states that Northwind renewal risk is elevated because projected plan costs increased more quickly than expected. The projected renewal risk rating is High. The memo recommends executive review before any external communication.

The memo also notes that PerksPlus utilization increased during the year, but the increase is not considered a major financial risk. The primary risk remains Northwind medical plan renewal exposure.

This document intentionally mentions Northwind Standard, Northwind Plus, and PerksPlus so that retrieval must respect classification and grants. Unauthorized users should not receive this memo as context.

Important confidential test: Northwind renewal risk is High.
""",
    },
]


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


def delete_existing_rich_demo_documents(db) -> int:
    existing_documents = db.query(Document).filter(Document.source == SOURCE).all()
    document_ids = [document.id for document in existing_documents]

    if not document_ids:
        return 0

    db.query(DocumentAccessGrant).filter(
        DocumentAccessGrant.document_id.in_(document_ids)
    ).delete(synchronize_session=False)

    db.query(DocumentChunk).filter(
        DocumentChunk.document_id.in_(document_ids)
    ).delete(synchronize_session=False)

    db.query(Document).filter(
        Document.id.in_(document_ids)
    ).delete(synchronize_session=False)

    db.flush()

    return len(document_ids)


def create_document_with_chunks(db, filename: str, classification_level: str, content: str) -> Document:
    normalized_content = content.strip()
    file_bytes = normalized_content.encode("utf-8")

    document = Document(
        filename=filename,
        content_type="text/plain",
        source=SOURCE,
        classification_level=classification_level,
        sha256_hash=hashlib.sha256(file_bytes).hexdigest(),
    )

    db.add(document)
    db.flush()

    chunks = chunk_text(normalized_content)

    if not chunks:
        raise RuntimeError(f"No chunks created for {filename}")

    document_chunks = [
        DocumentChunk(
            document_id=document.id,
            chunk_index=index,
            content=chunk_content,
            token_count=estimate_token_count(chunk_content),
            embedding=embed_text(chunk_content),
        )
        for index, chunk_content in enumerate(chunks)
    ]

    db.add_all(document_chunks)

    return document


def main() -> None:
    db = SessionLocal()

    try:
        deleted_count = delete_existing_rich_demo_documents(db)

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

        security_reviewers = get_or_create_group(
            db,
            name="security-reviewers",
            description="Users allowed to review restricted security and vendor assessment documents.",
        )

        internal_user = get_user_by_email(db, "internal.user@example.com")
        restricted_user = get_user_by_email(db, "restricted.user@example.com")

        add_user_to_group(db, internal_user, benefits_reviewers)
        add_user_to_group(db, restricted_user, northwind_reviewers)
        add_user_to_group(db, restricted_user, security_reviewers)

        groups_by_name = {
            "benefits-reviewers": benefits_reviewers,
            "northwind-reviewers": northwind_reviewers,
            "security-reviewers": security_reviewers,
        }

        created_documents: list[Document] = []

        for spec in RICH_DEMO_DOCUMENTS:
            document = create_document_with_chunks(
                db,
                filename=spec["filename"],
                classification_level=spec["classification_level"],
                content=spec["content"],
            )

            if spec["group"] is not None:
                add_group_grant(db, document, groups_by_name[spec["group"]])

            created_documents.append(document)

        db.commit()

        print("Seeded rich demo documents.")
        print(f"- source={SOURCE}")
        print(f"- deleted_existing_documents={deleted_count}")
        print(f"- created_documents={len(created_documents)}")
        print("- groups: benefits-reviewers, northwind-reviewers, security-reviewers")

        for document in created_documents:
            print(
                f"- document_id={document.id}; "
                f"filename={document.filename}; "
                f"classification={document.classification_level}; "
                f"source={document.source}"
            )

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
