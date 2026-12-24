"""Convert a locally supplied operation sound. miniaudio is build-only."""
import argparse
from pathlib import Path
import wave


def prepare(source):
    import miniaudio

    decoded = miniaudio.decode(source.read_bytes(), nchannels=2, sample_rate=44100)
    pcm = decoded.samples
    # Remove only silent stereo frames so short capture intervals work.
    while len(pcm) and pcm[-1] == pcm[-2] == 0:
        del pcm[-2:]
    if not pcm:
        raise ValueError('Empty capture sound')
    target = Path(__file__).resolve().parents[1] / 'build' / 'capture.wav'
    target.parent.mkdir(exist_ok=True)
    with wave.open(str(target), 'wb') as output:
        output.setparams((2, 2, 44100, 0, 'NONE', 'not compressed'))
        output.writeframes(pcm.tobytes())
    print(target, len(pcm) // 2, 'frames')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    prepare(parser.parse_args().source)
