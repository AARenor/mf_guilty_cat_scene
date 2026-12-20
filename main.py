"""An original breakfast-table illustration, drawn as layered ink and gouache."""
from math import ceil, cos, hypot, pi, sin
from pathlib import Path
from random import Random
import struct
import zlib

SIZE = 1024
S = 4                        # Logical drawing units are 1/512 of the panel.
N = 512 * S                  # Render to a two-times supersampled RGB canvas.


def rgb(hex_color):
    return bytes.fromhex(hex_color)


def contours(data):
    tokens = iter(data.split())
    paths = []
    for cmd in tokens:
        if cmd == 'M':
            x, y = float(next(tokens)), float(next(tokens))
            paths.append([(x, y)])
        elif cmd == 'Z':
            paths[-1].append(paths[-1][0])
            x, y = paths[-1][0]
        else:
            if cmd == 'L':
                x, y = float(next(tokens)), float(next(tokens))
                paths[-1].append((x, y))
                continue
            if cmd == 'Q':
                a, b, u, v = (float(next(tokens)) for _ in range(4))
                c, d = (u + 2*a) / 3, (v + 2*b) / 3
                a, b = (x + 2*a) / 3, (y + 2*b) / 3
            elif cmd == 'C':
                a, b, c, d, u, v = (float(next(tokens)) for _ in range(6))
            else:
                raise ValueError(cmd)
            length = hypot(a-x, b-y) + hypot(c-a, d-b) + hypot(u-c, v-d)
            steps = max(4, ceil(length / 3))
            for i in range(1, steps + 1):
                t = i / steps
                s = 1 - t
                paths[-1].append((s**3*x + 3*s*s*t*a + 3*s*t*t*c + t**3*u,
                                  s**3*y + 3*s*s*t*b + 3*s*t*t*d + t**3*v))
            x, y = u, v
    return paths


def oval(x, y, a, b, angle=0):
    co, si = cos(angle), sin(angle)
    pts = []
    for i in range(64):
        t = i * pi / 32
        u, v = a*cos(t), b*sin(t)
        pts.append((x + u*co - v*si, y + u*si + v*co))
    return pts


class Canvas:
    def __init__(self):
        self.data = bytearray()
        for y in range(N):
            t = min(y / (335*S), 1)
            self.data.extend(bytes((int(249-13*t), int(225-23*t), int(183-24*t))) * N)

    def fill(self, paths, color):
        color = rgb(color)
        low = max(0, ceil(S * min(y for p in paths for _, y in p) - .5))
        high = min(N, ceil(S * max(y for p in paths for _, y in p) - .5))
        if low >= high:
            return
        crossings = [[] for _ in range(high - low)]
        for points in paths:
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if y0 > y1:
                    x0, y0, x1, y1 = x1, y1, x0, y0
                if y0 == y1:
                    continue
                lo, hi = max(low, ceil(S*y0-.5)), min(high, ceil(S*y1-.5))
                step = (x1-x0)/(y1-y0)
                x = S*x0 + (lo+.5-S*y0)*step
                for y in range(lo, hi):
                    crossings[y-low].append(ceil(x-.5))
                    x += step
        for y, row in enumerate(crossings, low):
            row.sort()
            start = y*N*3
            for a, b in zip(row[0::2], row[1::2]):
                a, b = max(a, 0), min(b, N)
                if a < b:
                    self.data[start+3*a:start+3*b] = color*(b-a)

    def stroke(self, points, color, width):
        path = [points[0]]
        for p in points[1:]:
            if hypot(p[0]-path[-1][0], p[1]-path[-1][1]) > .0001:
                path.append(p)
        closed = path[0] == path[-1]
        if closed:
            path.pop()
        normals = []
        for (x, y), (u, v) in zip(path, path[1:] + (path[:1] if closed else [])):
            h = hypot(u-x, v-y)
            normals.append(((y-v)/h, (u-x)/h))
        if not closed:
            normals = normals[:1] + normals + normals[-1:]
        left, right = [], []
        r = width/2
        for i, (x, y) in enumerate(path):
            u, v = normals[i-1 if closed else i]
            a, b = normals[i if closed else i+1]
            m = r / max(.51, 1 + a*u + b*v)
            dx, dy = (a+u)*m, (b+v)*m
            left.append((x+dx, y+dy))
            right.append((x-dx, y-dy))
        if closed:
            self.fill([left, right], color)
        else:
            self.fill([left + right[::-1]], color)
            for x, y in (path[0], path[-1]):
                self.fill([oval(x, y, r, r)], color)

    def shape(self, data, color, ink=None, width=2):
        paths = contours(data)
        self.fill(paths, color)
        if ink:
            for points in paths:
                self.stroke(points, ink, width)

    def line(self, data, color, width):
        for points in contours(data):
            self.stroke(points, color, width)

    def ellipse(self, x, y, a, b, color, angle=0, ink=None, width=2):
        p = oval(x, y, a, b, angle)
        self.fill([p], color)
        if ink:
            self.stroke(p + p[:1], ink, width)

    def png(self):
        # Box resolve followed by sparse, neutral paper tooth, identical on every run.
        rand = Random(5383)
        buf = bytearray()
        data = self.data
        stride = N*3
        for y in range(SIZE):
            start = y * 2 * stride
            a = data[start:start+stride]
            b = data[start+stride:start+2*stride]
            row = bytearray(3*SIZE)
            for c in range(3):
                row[c::3] = bytes((w+x+u+v+2)//4 for w,x,u,v in
                                  zip(a[c::6], a[c+3::6], b[c::6], b[c+3::6]))
            for _ in range(46):
                j = 3*rand.randrange(SIZE)
                delta = rand.choice((-8, -5, -3, 3, 5, 8))
                row[j:j+3] = bytes(min(255, max(0, k+delta)) for k in row[j:j+3])
            buf.extend(b'\x01' + row[:3])
            buf.extend((v-u)&255 for v,u in zip(row[3:], row))

        def chunk(name, body):
            return struct.pack('>I', len(body)) + name + body + struct.pack('>I', zlib.crc32(name + body))

        return (b'\x89PNG\r\n\x1a\n'
                + chunk(b'IHDR', struct.pack('>IIBBBBB', SIZE, SIZE, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(buf, 9)) + chunk(b'IEND', b''))


def room(p):
    s, l = p.shape, p.line
    # The window is a quiet, cool accent; the block of sunlight ties it to the table.
    s('M 0 0 L 162 0 L 162 258 Q 162 279 150 280 L 0 280 Z', 'e0aa7e')
    s('M 0 0 L 147 0 L 147 254 L 0 254 Z', 'c28f69')
    s('M 0 0 L 135 0 L 135 242 L 0 242 Z', 'b5bd9e')
    s('M 0 133 C 37 143 84 124 135 150 L 135 242 L 0 242 Z', 'a4ac8d')
    s('M 0 189 C 48 169 79 207 135 179 L 135 242 L 0 242 Z', '929f83')
    s('M 30 0 L 48 0 L 122 242 L 103 242 Z', 'c7ccb0')
    s('M 0 88 L 135 88 L 135 101 L 0 101 Z', 'ebc493')
    s('M 0 99 L 135 99 L 135 103 L 0 103 Z', 'c89973')
    s('M 55 0 L 65 0 L 65 242 L 55 242 Z', 'eed0a3')
    s('M 64 0 L 68 0 L 68 242 L 64 242 Z', 'cc9e77')
    s('M 0 239 L 151 239 L 162 256 Q 163 261 158 262 L 0 262 Z', 'f3d4a0')
    s('M 0 258 L 161 258 L 160 268 L 0 268 Z', 'bf8b68')
    s('M 176 0 L 193 0 L 272 328 L 249 328 Z', 'f5d6a5')
    s('M 0 331 Q 248 333 512 327 L 512 512 L 0 512 Z', 'a86d52')
    s('M 0 337 Q 248 340 512 331 L 512 512 L 0 512 Z', 'dd9e68')
    s('M 0 338 Q 171 340 288 337 L 387 512 L 0 512 Z', 'eab27a')
    s('M 0 352 Q 185 360 512 350 L 512 359 Q 254 370 0 360 Z', 'd79764')
    s('M 0 469 C 94 468 213 462 323 469 C 399 474 444 470 512 469 L 512 471 C 396 479 352 469 299 472 C 208 466 77 476 0 472 Z', 'cb8b5e')
    l('M -8 475 C 98 478 164 470 238 473', 'f1bc86', 1.2)
    l('M 354 426 C 398 418 479 426 527 419', 'cd8c5e', 1.5)
    l('M 387 433 Q 461 428 507 431', 'edaf76', 1.5)
    l('M 7 392 C 23 389 35 390 47 391', 'ce925f', 1.5)
    l('M 306 490 Q 332 489 351 491', 'd59461', 1.6)
    l('M 38 498 Q 98 491 128 495', 'e1a670', 1.4)
    l('M 437 487 Q 473 484 492 488', 'd59665', 1.4)
    p.ellipse(349, 365, 142, 24, 'cd8a5e', -.02)
    p.ellipse(343, 363, 104, 17, 'ad6b4c', -.02)
    p.ellipse(135, 391, 92, 22, 'cf9062', .07)


INK = '472c2c'
FUR = 'dd844c'
CREAM = 'ffe2a9'


def cat_body(p):
    s, l, e = p.shape, p.line, p.ellipse
    # The tail coils behind a rigid, almost ceremonially upright pose.
    s('M 371 351 C 401 333 431 356 450 331 C 461 316 449 301 438 309 C 430 316 425 314 422 309 C 416 297 440 282 456 286 C 479 292 488 321 473 343 C 455 370 415 378 376 369 Z', 'bd643f', INK, 3)
    s('M 428 301 C 440 287 456 289 465 299 C 454 293 445 297 439 304 Q 434 310 429 309 Q 425 309 428 301 Z', 'e58f52')
    s('M 450 330 C 454 324 454 319 453 315 C 459 315 470 318 479 313 C 480 320 480 325 478 329 C 469 335 461 335 450 330 Z', '8a4936')
    s('M 421 348 Q 432 346 442 340 Q 449 346 451 360 Q 441 365 431 367 Q 430 354 421 348 Z', '8a4936')
    s('M 255 220 C 244 245 250 267 249 290 C 245 312 226 331 239 349 C 251 366 277 369 309 370 L 386 374 C 420 377 436 361 433 340 C 431 320 419 311 407 294 C 394 272 401 242 379 217 Z', FUR, INK, 3.4)
    s('M 359 229 C 395 231 388 273 405 300 C 418 321 434 333 427 352 C 420 370 393 371 365 367 C 381 352 379 331 366 310 C 359 291 353 257 359 229 Z', 'b8633f')
    s('M 393 299 Q 388 314 379 325 Q 396 320 408 310 L 402 300 Z', '884635')
    s('M 407 316 Q 404 331 395 341 Q 413 337 419 328 Z', '884635')
    s('M 253 253 C 277 250 312 246 348 254 C 349 268 348 279 353 290 L 346 287 C 348 302 341 313 347 337 C 352 353 351 362 334 366 C 306 372 270 364 251 350 C 238 338 249 313 252 298 C 254 281 251 265 253 253 Z', CREAM)
    s('M 252 265 Q 273 278 291 276 Q 319 278 348 259 C 348 270 348 278 352 288 Q 339 285 328 289 Q 309 297 290 287 Q 275 301 251 291 Z', 'f3bf80')
    l('M 265 301 Q 261 313 266 323', 'f4c88c', 2)
    l('M 273 302 Q 272 309 276 315', 'f4c88c', 1.5)
    l('M 389 328 C 378 333 373 347 380 354', '8d4a38', 2.4)
    # Forelegs disappear into two suspiciously neat mittens.
    s('M 292 306 C 298 304 311 303 320 308 C 315 323 319 342 321 355 C 323 366 316 372 299 372 C 284 372 274 368 275 360 C 275 351 280 350 286 346 C 292 339 289 324 292 306 Z', 'fbd695')
    l('M 292 307 C 289 325 292 338 286 345 C 278 350 273 354 275 362 C 278 372 297 373 308 370', '8e5339', 2.6)
    s('M 319 310 C 328 303 341 300 346 305 C 347 315 345 332 349 349 C 358 355 362 365 356 370 C 350 377 321 379 312 372 C 305 366 308 355 316 350 C 320 339 316 320 319 310 Z', CREAM)
    l('M 347 311 C 344 327 347 341 349 349 C 355 354 363 363 356 370 C 350 378 321 378 312 372 C 304 367 309 354 316 350 C 320 340 316 322 319 310', '794633', 2.7)
    l('M 320 371 Q 318 366 321 363 M 333 374 Q 331 369 334 366 M 286 367 Q 284 362 287 360', 'c78b5f', 2)
    e(325, 360, 8, 2.6, 'fff0c8', -.27)
    # Coffee on the immaculate mitten gives the innocent act away.
    s('M 281 354 C 285 350 292 350 296 354 C 301 358 298 364 292 366 C 285 368 279 364 280 359 Q 280 356 281 354 Z', '6b392f')


def cat_face(p):
    s, l, e = p.shape, p.line, p.ellipse
    s('M 223 160 C 210 139 201 104 207 75 C 224 76 251 96 272 121 C 300 109 327 109 349 118 C 370 94 402 76 421 71 C 426 98 420 140 404 162 C 416 176 420 195 417 212 L 426 230 L 413 229 L 417 242 L 405 239 C 392 261 366 273 338 277 C 298 286 254 277 227 259 C 214 252 210 244 207 234 L 194 230 L 203 223 L 194 217 L 205 214 C 200 191 207 172 223 160 Z', FUR, INK, 3.6)
    s('M 362 124 Q 388 96 414 81 C 417 105 409 133 399 147 Q 388 130 362 124 Z', '9c5145')
    s('M 374 122 Q 393 100 410 91 C 409 111 403 125 397 134 Q 386 126 374 122 Z', 'e59b7c')
    s('M 225 145 Q 213 119 213 85 C 229 94 248 107 259 123 Q 241 129 225 145 Z', '9c5145')
    s('M 226 133 Q 220 119 218 96 Q 238 106 249 122 Q 232 124 226 133 Z', 'e9a485')
    s('M 213 177 C 224 152 240 139 266 133 C 291 125 317 125 344 133 C 318 134 306 159 280 166 C 256 174 233 164 213 201 Z', 'efa460')
    s('M 373 138 C 397 153 413 176 412 201 Q 413 222 418 226 L 407 225 Q 392 259 353 268 Q 380 243 380 213 C 385 185 373 172 365 166 Z', 'c97044')
    s('M 277 122 Q 289 118 300 117 C 301 128 298 141 292 150 Q 281 147 277 122 Z', '97503a')
    s('M 306 116 Q 317 116 327 117 Q 324 139 313 153 Q 306 146 306 116 Z', '97503a')
    s('M 334 119 Q 342 120 349 123 Q 345 137 333 143 Q 336 133 334 119 Z', 'a4583c')
    s('M 204 190 Q 217 186 231 199 Q 214 196 203 201 Z', 'a8593d')
    s('M 409 179 Q 398 178 384 191 Q 401 186 412 191 Z', '965037')
    s('M 412 196 Q 402 193 390 204 Q 405 201 413 205 Z', '965037')
    s('M 206 220 C 222 214 243 219 261 223 C 275 225 279 216 293 217 C 307 216 315 227 331 224 C 352 222 376 210 400 216 L 414 231 L 403 228 L 405 238 Q 395 254 371 263 C 324 281 268 279 233 259 Q 215 250 210 236 L 202 231 L 212 229 Z', CREAM)
    s('M 223 245 C 250 260 271 266 304 266 C 344 268 373 252 401 241 C 387 261 357 270 329 274 C 291 281 248 267 223 245 Z', 'f4c48a')
    s('M 227 230 C 243 225 259 229 264 237 C 262 245 237 244 229 240 Q 224 236 227 230 Z', 'e9a27c')
    s('M 344 235 C 351 227 374 223 383 229 C 386 237 363 243 348 241 Z', 'e9a27c')
    # A lowered brow and a high brow make the innocent stare visibly forced.
    l('M 222 176 Q 240 168 260 179', '63352d', 5.2)
    l('M 311 160 C 325 145 348 143 363 155', '63352d', 5)
    left = 'M 220 202 C 222 190 237 184 251 185 C 267 186 281 194 281 205 C 280 216 264 221 250 220 C 233 219 220 213 220 202 Z'
    right = 'M 301 198 C 301 183 315 171 334 171 C 354 169 375 182 377 199 C 379 216 361 225 341 226 C 320 228 300 216 301 198 Z'
    s(left, 'fff3d4')
    s(right, 'fff3d4')
    # Small, far-left pupils leave a conspicuous white gap: the cat is watching the mug.
    e(232, 201, 11.2, 13.2, '617a64', -.15)
    e(229.5, 201, 7.2, 11.2, '25282a', -.13)
    e(313, 198, 13.2, 17.2, '617a64', -.13)
    e(309.5, 198, 8.2, 14.2, '25282a', -.13)
    l(left, INK, 3.3)
    l(right, INK, 3.3)
    e(226, 194, 3.5, 4.1, 'fff6df')
    e(305.5, 190, 3.8, 4.4, 'fff6df')
    s('M 282 223 C 286 220 300 220 305 223 Q 308 226 303 230 L 297 236 Q 294 239 291 235 L 283 229 Q 280 226 282 223 Z', '874840', INK, 1.8)
    l('M 286 224 Q 292 223 296 224', 'e6a184', 1.4)
    l('M 294 237 L 294 241 M 281 245 Q 288 249 294 245 Q 303 251 314 243', INK, 2.8)
    s('M 287 254 Q 297 258 307 252 Q 304 260 295 260 Q 289 259 287 254 Z', 'cb8a68')
    for x, y in [(265, 233), (272, 237), (262, 240), (320, 236), (328, 230), (330, 238)]:
        e(x, y, 1.4, 1.15, 'ab6a52')
    l('M 253 236 C 232 233 216 229 194 231 M 251 240 Q 219 240 201 248 M 252 244 Q 232 249 220 258', '784936', 1.4)
    l('M 338 234 C 359 227 388 221 417 223 M 340 238 Q 382 232 420 237 M 341 243 Q 375 241 399 249', '784936', 1.4)
    # One oversized comic sweat drop breaks the perfectly innocent pose.
    s('M 430 157 C 422 172 418 181 421 189 C 424 198 438 198 442 189 C 446 180 438 168 430 157 Z', '80b8b0', INK, 2.2)
    l('M 427 176 Q 424 182 427 186', 'd8e6cf', 2)


def paw(p, x, y, scale, angle, color):
    co, si = cos(angle), sin(angle)

    def transform(points):
        return [(x+scale*(a*co-b*si), y+.64*scale*(a*si+b*co)) for a,b in points]

    pad = contours('M -7 5 C -8 2 -4 1 -3 -1 C -1 -4 1 -4 3 -1 C 5 1 8 2 7 5 C 7 8 3 9 0 8 C -3 9 -7 8 -7 5 Z')[0]
    p.fill([transform(pad)], color)
    for a,b,ra,rb,rot in [(-7,-3.6,2.4,3.3,-.48),(-2.7,-8,2.4,3.1,-.12),
                            (2.9,-8,2.4,3.2,.15),(7,-3.9,2.4,3.3,.46)]:
        p.fill([transform(oval(a,b,ra,rb,rot))], color)


def coffee(p):
    s, l, e = p.shape, p.line, p.ellipse
    # The dark pool stays connected to the lip and reaches toward the first print.
    spill = 'M 159 383 C 166 383 182 387 184 395 C 185 401 178 407 191 409 C 212 412 219 420 212 427 C 207 432 210 436 220 439 C 237 444 237 454 220 459 C 207 463 183 459 167 464 C 144 472 118 472 104 467 C 94 462 96 457 82 456 C 66 456 56 451 58 445 C 62 435 83 434 89 428 C 96 422 90 417 109 417 C 125 417 129 409 139 405 C 149 401 156 402 158 393 Z'
    s(spill, '6b392f', '8f4c38', 3)
    s('M 164 390 C 175 393 175 398 172 405 C 170 412 185 417 198 418 C 214 421 196 426 199 434 Q 200 440 217 444 C 227 448 224 452 214 454 C 196 456 186 452 164 459 C 144 465 113 468 109 460 C 106 452 97 453 80 450 C 63 448 72 443 84 439 C 102 434 103 429 103 424 C 104 421 125 423 138 413 C 148 406 163 408 164 390 Z', '3d2527')
    l('M 85 444 C 105 441 107 436 111 432 M 114 455 C 127 462 151 456 165 453 M 168 421 Q 181 418 194 423 M 191 449 Q 208 451 215 447', 'c17a50', 2)
    l('M 118 455 Q 132 458 143 456 M 172 421 Q 181 420 186 421', 'e8b47d', 1.2)
    e(61, 425, 5, 2.8, '844837', -.38)
    e(49, 433, 2.6, 1.45, '9a573b', -.21)
    e(108, 479, 7, 2.7, '844837', .19)
    e(227, 431, 3.2, 1.5, '8e4a38', .16)
    # Four larger prints make one unambiguous route from spill to tucked paws.
    paw(p, 240, 447, 1.45, 1.48, '4b2929')
    paw(p, 272, 433, 1.32, 1.10, '502c2a')
    paw(p, 300, 410, 1.20, .95, '552f2b')
    paw(p, 322, 385, 1.08, .58, '5d332c')


def mug(p):
    s, l, e = p.shape, p.line, p.ellipse
    deep = '1d343b'
    # Deep petrol against the warm wood keeps the overturned silhouette legible.
    s('M 97 328 C 92 304 104 284 121 285 C 142 284 153 310 148 334 L 134 335 C 139 317 131 299 121 300 C 112 300 107 314 112 331 Z', '2b5d66', deep, 3.4)
    l('M 102 311 C 105 297 114 290 123 291 Q 129 292 133 297', '8fb8a8', 2.6)
    s('M 84 317 C 103 313 159 321 184 329 C 199 347 191 383 175 400 C 147 404 105 396 78 381 C 66 373 63 331 84 317 Z', '2f6370', deep, 4)
    s('M 76 357 C 99 372 138 383 180 380 L 175 398 C 143 403 103 394 80 379 Q 73 373 76 357 Z', '1f4652')
    s('M 88 321 C 112 318 142 327 166 331 L 155 350 Q 118 336 78 342 Q 80 329 88 321 Z', '5f918b')
    l('M 89 322 Q 79 336 80 350 Q 80 367 87 381', 'a7c7b2', 2.5)
    l('M 98 328 Q 123 327 149 336', 'b4cfb6', 2.7)
    l('M 94 373 C 110 382 138 388 154 389', '4f8583', 2.3)
    e(176, 365, 24, 38, 'c0c7a8', .24, deep, 3.5)
    e(177, 365, 18.3, 31.7, '1d383d', .24)
    s('M 165 346 C 171 336 184 329 189 343 C 179 335 169 349 164 360 Q 160 369 159 365 Z', '58786a')
    s('M 158 372 C 171 375 184 366 191 369 C 189 383 180 399 170 399 C 160 398 158 384 158 372 Z', '46292a')
    s('M 161 382 C 168 386 173 391 178 391 C 172 394 176 400 183 405 C 175 408 165 410 157 406 C 165 398 160 392 161 382 Z', '57322c')
    l('M 166 387 Q 170 391 173 391 M 161 402 Q 158 405 154 406', 'c17a50', 1.6)
    l('M 172 330 C 183 325 194 332 198 348 M 156 360 Q 152 377 157 386 M 176 396 Q 186 392 191 382', 'd7d4a8', 2.8)
    l('M 206 375 Q 211 366 211 357 M 213 380 Q 219 376 222 371', '8a563d', 3)


def main():
    panel = Canvas()
    room(panel)
    coffee(panel)
    cat_body(panel)
    cat_face(panel)
    mug(panel)
    output = Path('/output')
    output.mkdir(exist_ok=True)
    (output / 'entry.png').write_bytes(panel.png())


if __name__ == '__main__':
    main()
