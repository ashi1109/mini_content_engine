import textwrap
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def generate_product_prompt(
    product_name: str,
    description: str,
) -> str:
    """
    Creates a product-photography prompt.

    This is currently deterministic so that the app works without
    requiring a paid LLM API. It can later be replaced by an LLM call.
    """

    return (
        f"Create a premium ecommerce lifestyle photograph featuring "
        f"{product_name}. Product details: {description}. Preserve the "
        f"product's visible shape, colours, material, proportions and design "
        f"from the supplied reference image. Place it in a clean, natural "
        f"commercial setting with soft studio lighting, realistic shadows, "
        f"high detail and an editorial product-photography composition. "
        f"Do not add text, logos, watermarks or unrelated products."
    )


def create_mock_generated_image(
    input_image_path: str,
    output_image_path: str,
    prompt: str,
) -> str:
    """
    Produces a presentation-ready mock result from the reference image.
    """

    time.sleep(4)

    input_path = Path(input_image_path)
    output_path = Path(output_image_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    image = Image.open(input_path).convert("RGB")
    image.thumbnail((900, 700))

    canvas_width = 1100
    canvas_height = 900

    canvas = Image.new(
        "RGB",
        (canvas_width, canvas_height),
        "white",
    )

    image_x = (canvas_width - image.width) // 2
    image_y = 80

    canvas.paste(
        image,
        (image_x, image_y),
    )

    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    title = "Generated Product Preview"

    title_bbox = draw.textbbox(
        (0, 0),
        title,
        font=font,
    )

    title_width = title_bbox[2] - title_bbox[0]

    draw.text(
        ((canvas_width - title_width) // 2, 30),
        title,
        fill="black",
        font=font,
    )

    shortened_prompt = textwrap.shorten(
        prompt,
        width=220,
        placeholder="...",
    )

    wrapped_prompt = textwrap.wrap(
        shortened_prompt,
        width=90,
    )

    prompt_y = image_y + image.height + 40

    for line in wrapped_prompt:
        draw.text(
            (70, prompt_y),
            line,
            fill="black",
            font=font,
        )
        prompt_y += 18

    canvas.save(
        output_path,
        quality=92,
    )

    return str(output_path)