from pathlib import Path
from PIL import Image, ImageOps
from PIL.ImageQt import fromqimage


def encode(image, stream, fmt):
    if fmt in ('jpg', 'jpeg'):
        rgba = fromqimage(image).convert('RGBA')
        rgb = Image.new('RGB', rgba.size, 'white')
        rgb.paste(rgba, mask=rgba.getchannel('A'))
        rgb.save(stream, 'JPEG', quality=92, subsampling=0)
    else:
        fromqimage(image).save(stream, 'PNG')


def animation(images, stream):
    frames = []
    for image in images:
        frame = fromqimage(image).convert('RGBA')
        frame.thumbnail((1280, 800))
        background = Image.new('RGB', frame.size, 'white')
        background.paste(frame, mask=frame.getchannel('A'))
        frames.append(background)
    size = tuple(max(f.size[i] for f in frames) for i in (0, 1))
    frames = [ImageOps.expand(f, ((size[0]-f.width)//2, (size[1]-f.height)//2,
                                  (size[0]-f.width+1)//2, (size[1]-f.height+1)//2),
                              fill='white') for f in frames]
    frames[0].save(stream, 'GIF', save_all=True, append_images=frames[1:], duration=800, loop=0)


def batch(images, path):
    path = Path(path)
    n = 0
    for image in images:
        while True:
            n += 1
            candidate = path.with_name(f'{path.stem}_{n:03d}{path.suffix}')
            try:
                stream = candidate.open('xb')
                break
            except FileExistsError:
                continue
        try:
            with stream:
                encode(image, stream, path.suffix[1:].lower())
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
