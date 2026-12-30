# EMP Video Rules

The only place EMP video rules live. Theo judged 74 kinds of movement one at a time on December 29, 2026. `emp_video.py` builds what is allowed and refuses the rest. The still rules in BRAND_RULES.md apply to every frame.

## The idea

Hold the pose. One thing moves: the heart, the color, the words or the instrument.

A video has to look like a video. In any announcement, figures, words and full-frame color change every second or two. A still post with one small moving part is not enough. If the maker's notes say QUIET, make an `ad`.

## Never

- Figures swaying, squashing, stretching, bouncing, flipping, or snapping between two poses
- Cutting closer and closer to a figure
- A stethoscope or syringe drawing itself on
- Color bars sliding through, or a bar sweeping in behind words
- Words fading in or bouncing in
- A heartbeat line that fades
- A big heart snapping between two sizes
- Photos drifting sideways or fading into each other
- A button that shows up late
- The frame shaking, or paper texture over it
- A figure touching the sides or top of the frame, or an oddly cropped face. A portrait may run off the bottom. The heart hands may come in from the edges.
- An open mouth or a tongue
- A circle or hoop where the brand heart could go

## Figures

- One or two silhouettes per video, counting the cover. Repeat one instead of adding a third.
- A new figure holds at least 1.5 seconds.
- They may float up and down, slide in and stop, scroll past in a line, or trail color copies behind them.
- A slow zoom is fine while the figure stays clear of the frame's edges.
- The instrument alone may change color, and it fades from one color to the next.
- Real people filmed dancing and turned into silhouettes are great. So are AI-made dancing silhouettes. The post maker can't make either one, so use only finished files Theo supplies.

## Color

- **Favorite change:** the brand heart opens from the middle to the next color. One move, 1.3 seconds, light easing. Never a circle.
- That heart is never navy or ink, and never coral on teal or mint. Those changes use a wipe.
- Hard cuts, fades and sideways wipes are fine. Cuts happen at most twice a second.

## Words

- They may hold still, arrive one word at a time, type on, slide up line by line, or fill the frame one giant word at a time.
- The accent may switch color on the beat. The last line may swap or roll to a new one.
- A short headline may repeat down the frame with one row lit at a time.
- A scrolling strip of words never covers or crops the picture.
- Friendly and warm, in EMP's voice (BRAND_RULES.md section 2). No orphans.
- 8 words or fewer in the headline, 14 or fewer in the supporting line.

## Numbers

Count up, roll like an odometer, or fill in 8 hearts, one per week. A giant number needs something else in the frame with it.

## Hearts

- Beat smoothly, float up, fill the frame in rows, or beat inside the logo. Heart hands may beat too.
- A spinning or swinging heart may leave its usual tilt while it moves. A spinning heart has white words over it.
- The heartbeat line draws on or scrolls at full strength.
- Drops are teal brand hearts. Earrings are brand hearts.

## Photos, clips and slides

- Photos may zoom slowly, hard cut, sit in a beating heart, or change frame color.
- Any real class clip is welcome. Words added to it follow the brand and never cover a face.
- Slides may push, hard cut, or stack up from the bottom.

## People talking

**Any video with a person talking ends on the logo outro. No exceptions.** The outro is "Line by line": the logo arrives one line at a time on ink, white words and coral heart, with rising notes, 2.4 seconds. Theo picked it on December 30, 2026.

- New clips of someone talking: use the `talk` video. It keeps their voice, plays the clips at full length and adds the outro by itself.
- A video that's already finished: `add_outro('in.mp4', 'out.mp4', cover_headline='Meet Mrs. Q', cover_at=9.5, faces=[[l, t, r, b]])`. It makes the two covers as well. If the video ends on an old logo, pass `old_end`, the second where that logo starts, so it's replaced.
- Never build another logo ending for a talking video, and never change the outro's colors, speed or sound.
- Music under the voice stops within 0.35 seconds of the outro starting, because the notes clash with it.
- No logo earlier in the video.
- **Color comes before the outro.** Footage of people gets a color grade: natural, bright, airy and professional. Skin looks like skin, and the picture is never darker than the original. **Every shot is perfectly exposed:** blacks as deep as the original's, and nothing newly blown out to white. Captions, brand orange and the outro keep their exact colors. Theo grades it and approves stills before a finished video is exported. The post maker leaves color alone.

## Logo, button and extras

- A video may end on the logo alone. Then no earlier frame has the logo.
- The logo may arrive one line at a time. A video may also have no logo.
- A button may pulse, and it is there from the first frame. Its sparkles are uneven in size, place and timing.
- Confetti is good.
- No medical icon patterns, tiles or textures. Theo never approved them.

## Sound and length

Loops run 2 to 4 seconds before they repeat. Several figures or slides run as long as they need to be read. Music may be built in when there is a file the school has the right to use. Without one the video is silent, and Mrs. Q adds a song in Instagram.

## Covers

Every video comes with two covers to pick from, saved next to it as `<name>-cover-1.png` and `<name>-cover-2.png`. The cover rules are in BRAND_RULES.md section 7a, and they're the same for every post. If the headline has more than 4 words, pass a shorter `cover_headline`. Covers use finished art, never a half-drawn frame.

For anyone talking, pick the most flattering still first. Open `cover_moments('in.mp4', 'moments.jpg')`, choose, and pass `cover_at` (seconds) with `faces` for that frame. The maker won't guess a moment for a talking video. With a face box it cuts the person out by itself, which is Theo's favorite kind of cover. A photo in a rounded frame is the last resort. When there are three good moments of the same person, use `cover_look='three'` or `'three-strips'` with `cover_stills`. Give the second cover its own moment with `cover_2={'cover_at': 12, 'faces': [...]}`.

## What to pass to `make_video()`

`format` is feed (4:5, the default), square, or story (9:16, also Reels and TikTok). `bg` is coral, teal, navy, ink, cream, sand, white or mint.

| video | Good for | Pass |
|---|---|---|
| `ad` | **The default.** Any announcement, class date, open seat, price or offer | `beats`: 2 to 4 short phrases, one idea each. The first has 1 to 4 words and lands huge. `accent` (a list), `headline` + `button` for the last call, `figures`, `bgs`. It is story size unless `format` says otherwise |
| `figures` | One message with silhouettes | `headline`, `accent`, `figures` (jump, duo, curly-hair, syringe, heart-hands), `bgs`, `move` (still, float, slide, trail, instrument, zoom, row), `change` (heart, cut, wipe, fade), `end_logo` |
| `words` | A plain message | `headline`, `accent`, `bg`, `style` (word, type, lines, giant, swap, roll, blink, rows), `swaps` for swap and roll, `end_logo` |
| `heartbeat` | A quiet background loop, never an announcement | `headline`, `accent`, `sub`, `button`, `bg`, `style` (draw, scroll) |
| `hearts` | Thank-yous, holidays, class pride | `headline`, `bg`, `style` (beat, float, grid, weeks, spin, hands), or `photo` + `faces` for a photo in the heart |
| `count` | 8 weeks, $2,500 | `number`, `headline`, `layout` (stat, stat_teal, payment, price) |
| `button` | A call to action | `headline`, `accent`, `sub`, `button`, `bg` |
| `slides` | Lists, reviews, questions, photo cuts | `slides`: 2 to 6 `make()` specs of one size, `change` (push, stack, cut), `end_logo` |
| `photo` | A class photo that zooms slowly | `photo`, `faces`, `headline`, `accent`, `layout` (photo, photo_top, square, story) |
| `talk` | Anyone talking: Mrs. Q, a student, a testimonial | `clips`: 1 to 6 files, played whole with their sound. `headline`, `accent` and `bg` are optional. Leave the headline out for upright clips, so they fill the frame. For the cover, `cover_headline`, `cover_at` and `faces` for that moment |
| `clips` | Phone clips from class, nobody talking | `clips`: 1 to 6 files, `seconds` each, `headline`, `accent`, `bg`, `talking=False` if they have sound |
| `logo` | An opener or closer | `bg`, `style` (beat, build) |
| `ready` | Theo's finished loops, no words needed | `name` (logo-heart, elite-rows, heart-wave, stethoscope, earring) |

`figures` and `words` also take `confetti=True`. Any video takes `music='song.mp3'`, and for the covers `cover_headline`, `cover_accent`, `cover_bg`, `cover_figure`, `cover_text` (top or bottom), `cover_look` (13 looks, listed in BRAND_RULES.md 7a), `cover_stills` and `cover_2`. `clips` and `talk` also take `cover_at` (seconds) and `cover_keep`. `covers(spec, 'name')` makes the two covers alone, and `check_covers([...])` checks finished ones.
