#!/usr/bin/env python3
"""디즈니 공주 6명 전신 PNG에서 얼굴·상반신 1:1 정사각 크롭(bust_*.png)을 만든다.

도감 카드는 다른 캐릭터(포켓몬·산리오)와 똑같은 1:1 칸을 쓰므로,
전신 그림에서 머리·어깨가 잘리지 않게 잡은 정사각을 따로 내보낸다.
빌리지에서는 기존 전신 PNG(cinderella.png 등)를 그대로 쓴다.
"""
from PIL import Image

# name: (머리 중심 x, 위쪽 y, 한 변 길이)  — 원본 PNG 좌표
CROPS = {
    'cinderella': (152, 4, 185),
    'rapunzel':   (182, 6, 195),
    'belle':      (126, 8, 178),
    'ariel':      (265, 2, 185),
    'snowwhite':  (205, 10, 185),
    'elsa':       (200, 44, 150),
}
OUT = 320


def crop_bust(path, cx, top, size):
    im = Image.open(path).convert('RGBA')
    W, H = im.size
    left = int(round(cx - size / 2))
    box = (left, top, left + size, top + size)
    canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    # 잘라낼 영역이 원본 밖으로 나가면 투명 여백으로 채운다
    sx0, sy0 = max(0, box[0]), max(0, box[1])
    sx1, sy1 = min(W, box[2]), min(H, box[3])
    canvas.paste(im.crop((sx0, sy0, sx1, sy1)), (sx0 - box[0], sy0 - box[1]))
    return canvas.resize((OUT, OUT), Image.LANCZOS)


if __name__ == '__main__':
    for name, (cx, top, size) in CROPS.items():
        crop_bust(f'assets/disney/{name}.png', cx, top, size).save(f'assets/disney/bust_{name}.png')
        print('saved', f'assets/disney/bust_{name}.png')
