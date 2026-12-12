"""Scenes and smart scenes, of the whole bridge or of one group."""

from __future__ import annotations

import builtins
from uuid import UUID

from hueify.clip import ClipClient, WritableEndpoint
from hueify.clip import models as m
from hueify.duration import Duration, to_milliseconds
from hueify.handles import ModelCollection, ModelHandle, Selection, results, write


class Scene(ModelHandle[m.Scene, m.SceneEvent]):
    """Stored light settings of one room or zone."""

    kind = m.ResourceType.SCENE
    event_model = m.SceneEvent

    async def activate(
        self,
        *,
        brightness: float | None = None,
        fade: Duration | None = None,
        dynamic: bool = False,
    ) -> None:
        """Show the scene. Pass dynamic to let its colors move."""
        action = m.SceneAction.DYNAMIC_PALETTE if dynamic else m.SceneAction.ACTIVE
        recall = m.SceneRecall(
            action=action,
            duration=None if fade is None else to_milliseconds(fade),
            dimming=None
            if brightness is None
            else m.DimmingState(brightness=brightness),
        )
        await write(self._endpoint.update(self.id, m.SceneUpdate(recall=recall)))

    @property
    def _endpoint(self) -> WritableEndpoint[m.Scene, m.SceneUpdate]:
        return self._clip.scenes


class SmartScene(ModelHandle[m.SmartScene, m.SmartSceneEvent]):
    """A schedule that switches scenes over the day."""

    kind = m.ResourceType.SMART_SCENE
    event_model = m.SmartSceneEvent

    async def activate(self) -> None:
        await self._recall(m.SmartSceneRecall(action="activate"))

    async def deactivate(self) -> None:
        await self._recall(m.SmartSceneRecall(action="deactivate"))

    async def _recall(self, recall: m.SmartSceneRecall) -> None:
        await write(self._endpoint.update(self.id, m.SmartSceneUpdate(recall=recall)))

    @property
    def _endpoint(self) -> WritableEndpoint[m.SmartScene, m.SmartSceneUpdate]:
        return self._clip.smart_scenes


class Scenes(ModelCollection[Scene, m.Scene, m.SceneEvent]):
    """All scenes of the bridge. Their names repeat between groups."""

    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, Scene, clip.scenes)


class SmartScenes(ModelCollection[SmartScene, m.SmartScene, m.SmartSceneEvent]):
    def __init__(self, clip: ClipClient) -> None:
        super().__init__(clip, SmartScene, clip.smart_scenes)


class GroupScenes(Selection[Scene, m.Scene]):
    """The scenes of one room or zone."""

    def __init__(self, clip: ClipClient, group_id: UUID) -> None:
        super().__init__(clip, Scene)
        self._group_id = group_id

    async def list(self) -> builtins.list[Scene]:
        scenes = await self.read_all()
        return [Scene(self._clip, scene.id, scene.name) for scene in scenes]

    async def read_all(self) -> builtins.list[m.Scene]:
        scenes = await results(self._clip.scenes.list())
        return [scene for scene in scenes if scene.group.rid == self._group_id]
