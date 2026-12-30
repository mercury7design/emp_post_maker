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

## Logo, button and extras

- A video may end on the logo alone. Then no earlier frame has the logo.
- The logo may arrive one line at a time. A video may also have no logo.
- A button may pulse, and it is there from the first frame. Its sparkles are uneven in size, place and timing.
- Confetti is good.
- A brand pattern may scroll only with rounded edges and a perfect loop.

## Sound and length

Loops run 2 to 4 seconds before they repeat. Several figures or slides run as long as they need to be read. Music may be built in when there is a file the school has the right to use. Without one the video is silent, and Mrs. Q adds a song in Instagram.

## Covers

Every video comes with a cover for the Instagram grid, saved next to it as `<name>-cover.png`. The grid shows tall 3:4 tiles.

- **One type size, always 128px,** in the same font, starting in the same spot. It never shrinks. If the words don't fit in 3 lines, shorten them with `cover_headline`, usually 2 to 5 words.
- The type is checked before the video is made and measured again on the finished cover. A cover that fails is refused.
- The words and the picture stay inside the middle 1080 x 1440 of the 1080 x 1920 file, because the grid cuts off the rest.
- A cover has a headline and one picture. No supporting line, button or logo. The profile picture sits right above the grid.
- It uses the video's colors and finished art, never a half-drawn frame. Vary `bg` from one video to the next so neighbors on the grid differ.

## What to pass to `make_video()`

`format` is feed (4:5, the default), square, or story (9:16, also Reels and TikTok). `bg` is coral, teal, navy, ink, cream, sand, white or mint.

| video | Good for | Pass |
|---|---|---|
| `ad` | **The default.** Any announcement, class date, open seat, price or offer | `beats`: 2 to 4 short phrases, one idea each. The first has 1 to 5 words and lands huge. `accent` (a list), `headline` + `button` for the last call, `figures`, `bgs`. It is story size unless `format` says otherwise |
| `figures` | One message with silhouettes | `headline`, `accent`, `figures` (jump, duo, curly-hair, syringe, heart-hands), `bgs`, `move` (still, float, slide, trail, instrument, zoom, row), `change` (heart, cut, wipe, fade), `end_logo` |
| `words` | A plain message | `headline`, `accent`, `bg`, `style` (word, type, lines, giant, swap, roll, blink, rows), `swaps` for swap and roll, `end_logo` |
| `heartbeat` | A quiet background loop, never an announcement | `headline`, `accent`, `sub`, `button`, `bg`, `style` (draw, scroll) |
| `hearts` | Thank-yous, holidays, class pride | `headline`, `bg`, `style` (beat, float, grid, weeks, spin, hands), or `photo` + `faces` for a photo in the heart |
| `count` | 8 weeks, $2,500 | `number`, `headline`, `layout` (stat, stat_teal, payment, price) |
| `button` | A call to action | `headline`, `accent`, `sub`, `button`, `bg` |
| `slides` | Lists, reviews, questions, photo cuts | `slides`: 2 to 6 `make()` specs of one size, `change` (push, stack, cut), `end_logo` |
| `photo` | A class photo that zooms slowly | `photo`, `faces`, `headline`, `accent`, `layout` (photo, photo_top, square, story) |
| `clips` | Phone clips from class | `clips`: 1 to 6 files, `seconds` each, `headline`, `accent`, `bg` |
| `logo` | An opener or closer | `bg`, `style` (beat, build) |
| `ready` | Theo's finished loops, no words needed | `name` (logo-heart, elite-rows, heart-wave, stethoscope, earring) |

`figures` and `words` also take `confetti=True`. Any video takes `music='song.mp3'`, and for the cover `cover_headline`, `cover_accent`, `cover_bg` and `cover_figure`. `clips` also takes `cover_at` (seconds). `cover(spec, 'name.png')` makes a cover alone, and `check_covers([...])` checks finished ones.
