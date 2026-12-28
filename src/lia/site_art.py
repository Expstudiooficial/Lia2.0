"""Small, self-contained SVG illustrations for generated pages. No network or fonts."""

from __future__ import annotations

import hashlib
import random


# Unit canvas is 600 x 520. Art inherits the page's palette.
def illustration(motif, key, *, small=False):
    rng = random.Random(hashlib.sha256(key.encode("utf8")).hexdigest())
    a = rng.randint(-20, 20)
    card = 'fill="var(--ink)" stroke="var(--paper)" stroke-width="4"'
    paper = 'fill="var(--paper)"'
    ink = 'fill="var(--ink)"'
    tint = 'fill="var(--accent)"'
    line = 'fill="none" stroke="var(--ink)" stroke-width="8" stroke-linecap="round"'
    if motif == "record":
        rings = "".join(f'<circle r="{r}"/>' for r in range(83, 212, 7))
        body = f"""<rect x="28" y="130" width="337" height="337" rx="8" {ink}/>
        <path d="M29 449L353 131M26 310L215 131M140 467L364 245" stroke="var(--accent)" stroke-width="36"/>
        <g transform="translate(347 237)"><circle r="218" {card}/><g stroke="var(--paper)" opacity=".42" fill="none">{rings}</g>
        <circle r="82" {tint}/><circle r="70" {paper}/><path d="M-65 -18 H65 V15 H-65Z" {tint}/><circle r="9" {ink}/></g>"""
    elif motif == "pizza":
        toppings = []
        for i in range(28):
            x, y = rng.uniform(-160, 160), rng.uniform(-160, 160)
            if x * x + y * y > 158**2:
                continue
            toppings.append(
                f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rng.randint(14,32)}" fill="#ffefbc"/>'
            )
            toppings.append(
                f'<path d="M{x:.0f} {y:.0f} q-44 -9 -21 -46 q41 4 21 46" fill="#225840"/>'
            )
        slices = "".join(
            f'<path d="M0 0 V-218" stroke="#712723" stroke-width="3" transform="rotate({i*45})"/>'
            for i in range(8)
        )
        body = f"""<circle r="237" cx="300" cy="260" {paper}/><circle r="215" cx="300" cy="260" fill="#eba457"/>
        <circle r="185" cx="300" cy="260" fill="#da4726"/><g transform="translate(300 260)">{''.join(toppings)}{slices}</g>"""
    elif motif == "cup":
        body = f"""<ellipse cx="288" cy="432" rx="212" ry="28" {ink}/>
        <path d="M422 218 C612 120 567 359 428 336" stroke="var(--paper)" stroke-width="37" fill="none"/>
        <path d="M100 178 H467 L448 305 Q428 427 280 427 Q128 427 114 305Z" {paper}/>
        <ellipse cx="283" cy="179" rx="184" ry="60" {paper}/><ellipse cx="283" cy="179" rx="159" ry="45" fill="#6b3422"/>
        <path d="M295 210 Q117 147 285 165 Q436 129 295 210" fill="#f1c195"/>
        <path d="M237 123 Q258 96 233 76 T232 15 M313 108 Q340 80 310 50" {line} opacity=".68"/>
        <circle cx="280" cy="322" r="63" {tint}/><path d="M245 321 C271 265 285 383 317 315" {line}/>"""
    elif motif == "bread":
        body = f"""<ellipse cx="301" cy="428" rx="242" ry="27" {ink}/>
        <path d="M74 374 Q34 177 200 113 C379 27 580 145 522 373 Q490 443 274 427 Q82 428 74 374" fill="#ad4820"/>
        <path d="M71 331 Q60 173 215 113 C397 45 541 165 532 262 Q409 374 71 331" fill="#f2ad50"/>
        <path d="M127 280 Q148 147 254 109 Q211 210 127 280M237 305 Q235 175 355 113 Q323 239 237 305M362 301 Q362 179 437 151 Q442 221 362 301" fill="#ffdf91"/>"""
    elif motif == "camera":
        body = f"""<rect x="52" y="122" width="496" height="317" rx="38" {card}/>
        <path d="M76 122 H178 L201 70 H366 L396 122 H528 V198 H72Z" {paper}/>
        <circle cx="292" cy="268" r="146" {card}/><circle cx="292" cy="268" r="122" {tint}/>
        <circle cx="292" cy="268" r="97" {ink}/><circle cx="326" cy="236" r="39" {paper}/>
        <circle cx="468" cy="160" r="17" {ink}/><path d="M95 95 H153" {line} stroke-width="18"/>"""
    elif motif == "flower":
        petals = "".join(
            f'<ellipse rx="48" ry="112" cy="-105" transform="rotate({i*30})" fill="var(--paper)" stroke="var(--ink)" stroke-width="3"/>'
            for i in range(12)
        )
        body = f"""<g transform="translate(300 260)">{petals}<circle r="71" {ink}/><circle r="57" {tint}/></g>"""
    elif motif == "book":
        body = f"""<path d="M47 98 Q172 66 302 143 Q421 58 553 98 V420 Q441 380 300 456 Q173 380 47 420 Z" {ink}/>
        <path d="M65 70 Q205 45 300 119 Q405 42 537 70 V385 Q425 351 300 432 Q169 356 65 385Z" {paper}/>
        <path d="M300 120 V431 M377 165 l97 -27 M377 210 l97 -27 M377 255 l97 -27 M377 300 l65 -19" {line}/>
        <circle cx="176" cy="219" r="78" {tint}/><path d="M141 219 H215 M178 182 V256" {line}/>"""
    elif motif == "bike":
        body = f"""<g stroke="var(--ink)" fill="var(--paper)" stroke-width="14">
        <circle cx="143" cy="332" r="123"/><circle cx="463" cy="332" r="123"/></g>
        <path d="M143 332 L260 332 L394 165 H214 Z M195 112 L260 332 M156 108 H222 M464 332 L356 83 H448" {line} style="stroke-width:18"/>
        <circle cx="260" cy="332" r="33" {ink}/><path d="M240 281L278 374" stroke="var(--accent)" stroke-width="10"/>"""
    elif motif in ("travel", "arch"):
        if motif == "travel":
            body = f"""<circle cx="374" cy="156" r="105" {paper}/>
            <path d="M-40 371 L151 141 L318 365 L436 240 L640 401 V570 H-40Z" {ink}/>
            <path d="M68 240L151 141L245 268L149 214L135 246Z" {paper}/>
            <path d="M-40 414 Q82 290 261 390 T660 316 V560 H-40" {tint}/>
            <path d="M304 532 Q368 468 289 453 T275 385 Q136 434 244 466 T176 540" {paper}/>"""
        else:
            body = f"""<path d="M79 435V172L314 61L524 189V435Z" {paper}/>
            <path d="M314 60V435H524V189Z" {ink}/><path d="M130 435V217L261 159V436ZM348 402V138L493 217V403Z" {tint}/>
            <path d="M382 156V405M454 198V406M43 438H563" {line}/>"""
    elif motif == "play":
        body = f"""<path d="M110 396 Q48 438 48 350 L108 152 Q126 97 211 137 L386 137 Q470 97 492 152 L548 350 Q548 456 460 386 L378 318 H211Z" {card}/>
        <path d="M131 217H225M178 169V265" stroke="var(--paper)" stroke-width="32"/>
        <circle cx="396" cy="236" r="27" {tint}/><circle cx="451" cy="186" r="27" {paper}/>"""
    else:
        n = rng.randint(8, 15)
        strokes = "".join(
            f'<ellipse rx="{rng.randint(65,105)}" ry="228" transform="rotate({i*180/n:.1f})"/>'
            for i in range(n)
        )
        body = f"""<g transform="translate(300 260)" fill="none" stroke="var(--ink)" stroke-width="6">{strokes}
        <circle r="65" {paper}/><circle r="36" {ink}/></g>"""
    angle = 0 if motif in ("travel", "arch", "cup") else a
    return f"""<svg viewBox="0 0 600 520" aria-hidden="true" focusable="false">
  <g transform="rotate({angle} 300 260)">{body}</g>
</svg>"""
