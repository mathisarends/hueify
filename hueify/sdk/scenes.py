"""Scene controls and name lookup scoped to a room or zone."""

from uuid import UUID

from hueify import models as m
from hueify.hueify import Hueify
from hueify.resources import SceneNamespace, SmartSceneNamespace, Transition
from hueify.sdk.collections import Handle, Reference, Selection
from hueify.sdk.operations import results, single, write


class Scene(Handle[m.SceneEvent]):
    kind = m.ResourceType.SCENE
    event_model = m.SceneEvent

    async def read(self) -> m.Scene:
        return await single(self._service.get(self.id))

    async def activate(
        self,
        *,
        brightness: float | None = None,
        fade: Transition | None = None,
        dynamic: bool = False,
    ) -> None:
        await write(
            self._service.activate(
                self.id,
                brightness=brightness,
                transition=fade,
                dynamic=dynamic,
            )
        )

    @property
    def _service(self) -> SceneNamespace:
        return self._clip.scenes


class SmartScene(Handle[m.SmartSceneEvent]):
    kind = m.ResourceType.SMART_SCENE
    event_model = m.SmartSceneEvent

    async def read(self) -> m.SmartScene:
        return await single(self._service.get(self.id))

    async def activate(self) -> None:
        await write(self._service.activate(self.id))

    async def deactivate(self) -> None:
        await write(self._service.deactivate(self.id))

    @property
    def _service(self) -> SmartSceneNamespace:
        return self._clip.smart_scenes


class GroupScenes(Selection[m.Scene, Scene]):
    def __init__(self, clip: Hueify, group_id: UUID) -> None:
        super().__init__(clip, Scene)
        self._group_id = group_id

    async def read_all(self) -> list[m.Scene]:
        endpoint = self._clip.scenes
        scenes = await results(endpoint.list())
        return [scene for scene in scenes if scene.group.rid == self._group_id]

    async def _discover(self) -> list[Reference]:
        snapshots = await self.read_all()
        return [Reference(scene.id, scene.name) for scene in snapshots]
