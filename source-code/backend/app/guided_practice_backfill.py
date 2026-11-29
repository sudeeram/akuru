"""Import results from existing Guided Tutor submissions; default is read-only."""

import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.models import GuidedPracticeAttempt, TutorQuestionSet
from app.services.guided_rewards import record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Record historical attempt summaries and XP')
    args = parser.parse_args()
    found = added = 0
    with Session(engine) as db:
        cursor = None
        while True:
            query = select(TutorQuestionSet).where(
                TutorQuestionSet.provenance['guidedPractice'].as_boolean().is_(True))
            if cursor:
                query = query.where(TutorQuestionSet.id > cursor)
            rows = list(db.scalars(query.order_by(TutorQuestionSet.id).limit(100)))
            if not rows:
                break
            cursor = rows[-1].id
            for row in rows:
                item = row.items[0] if row.items else {}
                if item.get('answer') is None or not item.get('releaseId'):
                    continue
                found += 1
                if db.get(GuidedPracticeAttempt, row.id) is None and args.apply:
                    record(db, row, item, submitted_at=row.created_at)
                    added += int(db.get(GuidedPracticeAttempt, row.id) is not None)
            if args.apply:
                db.commit()
    print(f'Existing Guided Tutor submissions: {found}. Historical reward records added: {added}.')


if __name__ == '__main__':
    main()
