import asyncio
import json
import sys

sys.path.insert(0, '.')

from app.database.session import get_session_factory
from app.services.intake import (
    confirm_intake_session,
    create_intake_session_service,
    process_intake_message,
)


async def test():
    factory = get_session_factory()
    async with factory() as session:
        # Create intake session
        intake = await create_intake_session_service(
            session, citizen_id='00000000-0000-0000-0000-000000000001'
        )
        await session.commit()
        print('Session created:', intake.id)
        
        # Process message
        output = await process_intake_message(
            session,
            intake_id=intake.id,
            citizen_id='00000000-0000-0000-0000-000000000001',
            text='Water logging on Main Street near the bus stop for three days.',
            language='en'
        )
        print('Output:', json.dumps(output, indent=2, default=str))
        
        # Confirm
        result = await confirm_intake_session(
            session,
            intake_id=intake.id,
            citizen_id='00000000-0000-0000-0000-000000000001',
            idempotency_key='test-key-123',
        )
        print('Confirm result:', json.dumps(result, indent=2, default=str))

asyncio.run(test())
