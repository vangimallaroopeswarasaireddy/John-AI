"""Central BrainOrchestrator unifying intent detection, routing, reasoning, and planning."""

from __future__ import annotations

from app.brain.intent import IntentResult, classify_intent
from app.brain.planner import TaskPlan, build_plan
from app.models.manager import ModelManager, model_manager
from app.models.router import ModelRouter, PrivacyLevel, model_router


class BrainOrchestrator:
    def __init__(
        self,
        manager: ModelManager | None = None,
        router: ModelRouter | None = None,
    ) -> None:
        self._manager = manager or model_manager
        self._router = router or model_router

    def analyze_intent(self, text: str) -> IntentResult:
        return classify_intent(text)

    async def plan_task(self, instruction: str) -> TaskPlan:
        return await build_plan(instruction, manager=self._manager, router=self._router)

    async def respond(self, message: str, *, privacy_level: PrivacyLevel = "local_only") -> dict:
        intent = classify_intent(message)
        decision = self._router.route(
            task_type=intent.recommended_task_type,
            privacy_level=privacy_level,
        )
        res = await self._manager.chat(
            decision.model,
            [{"role": "user", "content": message.strip()}],
        )
        return {
            "intent": intent.intent,
            "provider": res.provider,
            "model": res.model,
            "latency_ms": res.latency_ms,
            "response": res.content,
            "routing_reason": decision.reason,
        }


brain_orchestrator = BrainOrchestrator()
