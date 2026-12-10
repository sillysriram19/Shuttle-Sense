from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Session, CoachAssignment

class AnalysisConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope['user']
        self.session_id = self.scope['url_route']['kwargs']['session_id']
        if not user.is_authenticated or not await self.allowed(user):
            await self.close(code=4403)
            return
        await self.accept()
        await self.send_json({'type': 'capabilities', 'analysis_available': False, 'detail': 'No inference model configured. Do not transmit frames.'})

    @database_sync_to_async
    def allowed(self, user):
        session = Session.objects.filter(pk=self.session_id).first()
        return bool(session and (user.is_staff or session.owner_id == user.id or CoachAssignment.objects.filter(coach=user, player_id=session.owner_id).exists()))

    async def receive_json(self, content, **kwargs):
        if content.get('type') == 'status':
            await self.send_json(await self.job_status())
        else:
            await self.send_json({'type': 'error', 'detail': 'Inference unavailable. Send status to inspect the job.'})

    @database_sync_to_async
    def job_status(self):
        session = Session.objects.filter(pk=self.session_id).first()
        return {'type': 'status', 'status': session.status, 'progress': session.progress} if session else {'type': 'error', 'detail': 'Session deleted.'}
