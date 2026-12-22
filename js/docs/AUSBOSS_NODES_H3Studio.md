# H3 Studio 🆎

Make a whole video in one place. Say what it is about, write a line for each part, and press **Make the video**. Every
part carries on from the one before. When one part comes out wrong, redo that part and keep the rest.

## Make your first video

1. Pick **Words**, and **Draft** to try the idea quickly.
2. In **The whole video**, say who or what is in it, where it is and what the light is like.
3. Write one line in each part: what happens in those seconds. Change the seconds, or drag the edges on the strip under
   the picture.
4. Press **Make the video**. You see each part as it is made.
5. Happy with it? Pick **Full** and make it again at H3's best size.

Do you already have a list like `0-5s she wakes up`, `5-10s she runs`? Paste it into any text box. It fills the parts.

## Three ways to start

- **Words**: H3 makes up everything from your text.
- **Start picture**: the video opens on your picture. A second picture is where it ends.
- **References**: up to 9 pictures, each with a job (a person, a place, an outfit, a thing, a style). Name them in your
  lines: *@1 hands @3 to @2*. A part only shows H3 the pictures it names. This way can also copy the moves of a video, swap
  the person in it, or copy a voice.

**Keep going from a video** starts the first part on the end of a clip you have. **Song under it** plays a song under the
finished video.

## New shot, or carry on

- **New shot** off: the part starts on the last frame before it and carries on.
- **New shot** on: the picture cuts to a new place or angle. Say what the new shot shows.

## Fix one part

- **Redo** makes a new take of that part. The arrows go back and forth between takes, and the one you leave on screen is
  the one in the video.
- Change a line and only that part is made again, with the parts that carry on from it. A new shot in References stands
  alone, so changing the part before it does not touch it.
- Go back to the old words and the old take comes back. Nothing is made twice.
- **Stop** keeps every part that was done.

## Let a text model write the lines

Connect a small text model, such as Qwen3-VL 8B, to **writer**. **Write the parts** turns your idea into one line for each
part. You read them first and pick **Use these**.

## If something looks wrong

- **The person changes over time.** Put the hair and clothes in The whole video, or use References with a picture.
- **The light flickers.** Say where steady light comes from, like *steady daylight from a window*, and redo the first
  part that flickers.
- **It cuts where you did not ask.** The line goes somewhere the camera cannot see yet. Turn **New shot** on for it.
- **It runs out of memory at the end of a part.** Turn **Low memory** on under **More**.

## Technical details

- A part that carries on starts from the last 39 frames (1.6 seconds) of the one before, picture and sound.
- H3 makes lengths in steps of 17 frames at 24 a second, so 5 seconds can come out as 5.2. A part runs up to 15 seconds,
  or 13.4 when it carries on.
- Draft is 832 × 480 and Full is 1344 × 768 for a wide video.
- **Speed** has to match the speed LoRA on your model. Auto expects the 8 step Turbo LoRA on `model` and the 6 step Pika
  LoRA on `ref_model`.
- Takes are saved in ComfyUI's output folder under `h3_studio`, with their prompt in a small text file beside them. Empty
  that folder when a video is finished. The finished video is saved in the output folder itself.
- Another model, LoRA or strength is another video: the parts are made again. The takes from before stay on the arrows.
- Only the models a run needs are loaded. With every part made, none are.
