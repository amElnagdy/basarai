"""Generation tools: list the options, start a Generation, then fetch it.

Starting returns at once; the image is made in the background (Codex stops a
tool after 60 seconds), so the Agent fetches the Generation until it is done.
"""

import base64
from uuid import UUID

import pydantic
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import BaseModel

from app.mcp.context import current_user_id, service_client, validation_error
from app.models.generation import (
    GenerateRequest,
    GenerationOptions,
    GenerationStatusEnum,
    ImagePresetEnum,
    LogoModeEnum,
    ProviderEnum,
)
from app.services import generations
from app.services.presets import generation_options


class StartedGeneration(BaseModel):
    id: str
    status: GenerationStatusEnum


def register(server: MCPServer) -> None:
    @server.tool(annotations=ToolAnnotations(title="List Generation options", read_only_hint=True))
    def list_generation_options() -> GenerationOptions:
        """List what a Generation can be made with: the Platform Presets, and the video lengths with their prices.

        - presets: named targets, such as an Instagram post or story, that fix a
          Generation's size and shape. Each has an id, a name such as "Instagram
          Story", its width and height in pixels, and its kind: image or video.
          Pass the id of an image preset as platform_preset to start_generation.
        - video_lengths: how long a video can be, in seconds, each with its Cost
          Estimate in US dollars on the User's own Gemini bill. Videos can't be
          started yet.
        """
        return generation_options()

    @server.tool(
        annotations=ToolAnnotations(
            title="Start a Generation",
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        )
    )
    async def start_generation(
        brand_id: UUID,
        prompt: str,
        platform_preset: ImagePresetEnum,
        provider: ProviderEnum,
        logo_mode: LogoModeEnum = LogoModeEnum.none,
    ) -> StartedGeneration:
        """Start making an on-brand image for a Brand; returns the Generation id at once.

        The image is made in the background, usually within a minute or two.
        Call get_generation with the returned id until its status is succeeded
        or failed. The Brand's Brand Kit, if complete, is used automatically.

        - prompt: what the image should show (3 to 4000 characters).
        - platform_preset: the id of a Platform Preset of kind image, from
          list_generation_options.
        - provider: openai or gemini; the Brand needs an active Provider Key for
          it (list_brands shows which providers have one).
        - logo_mode: none (default), prompt (describe the logo in the prompt),
          watermark (stamp the Brand logo on the image) or both. Watermark and
          both need a logo uploaded in the web app.

        Each Generation is paid for with the Brand's own Provider Key. At most 3
        Generations started by Agents may run at once across all the User's
        Brands; a 4th is refused until one of them finishes.
        """
        try:
            request = GenerateRequest(
                prompt=prompt, provider=provider, platform_preset=platform_preset, logo_mode=logo_mode
            )
        except pydantic.ValidationError as e:
            raise validation_error(e) from None
        row = await generations.start_agent_generation(
            service_client(), current_user_id(), brand_id, request
        )
        return StartedGeneration(id=row["id"], status=row["status"])

    @server.tool(annotations=ToolAnnotations(title="Get a Generation", read_only_hint=True))
    def get_generation(generation_id: UUID) -> CallToolResult:
        """Fetch a Generation by id: its status, and once finished its image or error.

        status is pending or processing while the image is being made (fetch
        again in a few seconds), succeeded or failed once done.

        - succeeded: a preview of about 512 px as image content, image_url (the
          public full-size PNG) and the metadata (platform_preset, width,
          height, provider, model, created_at, completed_at).
        - failed: error_code and error_message, which says what the User can do.
        """
        fetched = generations.get_agent_generation(
            service_client(), current_user_id(), generation_id
        )
        meta = fetched.generation.model_dump(mode="json")
        content: list[ImageContent | TextContent] = []
        if fetched.preview_png is not None:
            content.append(
                ImageContent(
                    type="image",
                    data=base64.b64encode(fetched.preview_png).decode(),
                    mime_type="image/png",
                )
            )
        content.append(TextContent(type="text", text=fetched.generation.model_dump_json()))
        return CallToolResult(content=content, structured_content=meta)
