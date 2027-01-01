# H3 Studio 🆎

Make a long video one part at a time. Say what it is about, write a line for each part, and make the first one. Like it?
Make the next, which carries on from it. Don't like it? Redo it before anything is built on top of it.

## Make your first video

1. Pick **Words**, and pick the size you want to keep: **Large** looks best, **Small** is quicker.
2. In **The whole video**, say who or what is in it, where it is and what the light is like.
3. Write one line in each part: what happens in those seconds. Change the seconds, or drag the edges on the strip under
   the picture.
4. Press **Make part 1** and watch it. **Redo part 1** gives you another take, and the arrows on the part go back to the
   one before.
5. Press **Make part 2**, and go on like that. After the last part the whole video is joined and saved.

**Pick the size before you start.** H3 makes a different video every time, so going from Small to Large gives you new
takes, not a bigger copy. Made a Small video you like? Keep it, and run it through **FlashVSR Upscale 🆎** (in
ComfyUI-AusBoss). That makes the same video bigger.

In a hurry, or going to bed? **Make all 4** (or **Make the rest**) makes every part that is left in one go. You can still
redo any part afterwards.

ComfyUI's own **Run** button does the same as the big button: it makes the next part and stops. Nodes you connect after
H3 Studio get the video once it is finished.

## Watch it

- **This part** plays one part again and again, so you can judge it.
- **Play all** plays every part you have made, in order.
- Click anywhere on the strip under the picture to play from there.

## Save and redo

- The finished video is saved in ComfyUI's output folder by itself.
- **Save** puts the parts you have so far in that folder as one video.
- **Redo all** makes new takes of every part you have made. The old takes stay on the arrows.

Do you already have a list like `0-5s she wakes up`, `5-10s she runs`? Paste it into any text box. It fills the parts.

## Three ways to start

- **Words**: H3 makes up everything from your text.
- **Start picture**: the video opens on your picture. A second picture is where it ends.
- **References**: up to 9 pictures, each with a job (a person, a place, an outfit, a thing, a style). Just write what
  happens. This way can also copy the moves of a video, swap the person in it, or copy a voice.

**Keep going from a video** starts the first part on the end of a clip you have. **Song** plays your song under the
finished video, or has the people in it sing it.

## Do I need @1 and @2?

No. Write *she walks in and sits down*, and every picture you added is used in every part.

The names help when H3 could mix people up. `@1` is your first picture, `@2` the second:

- **To say who does what:** *@1 hands the cup to @2*.
- **To leave somebody out of a part.** Once you use a name anywhere, a part only shows the pictures it names. A place or a
  style nobody names still counts for every part. Parts you already made stay as they are; press **Redo** on one to make
  it again with only its own pictures.

Click the **@1** on a picture to type it for you.

You do not have to ask H3 to keep the face, the hair or the clothes of a picture. The node already does that.

## Make them sing your song

1. Add your **Song** and pick **They sing it**.
2. Set **Song from** to the second where you want it to start.
3. Press **As long as the song** to add enough parts for the whole song, or leave it out for a short clip.
4. Paste the words of the song in **Lyrics**, a line each, and press **Tap along**. The song plays, and you press **Space**
   at the start of every line. It works without the words too, but the mouth fits better with them.
5. Say who sings in each part and what they do: *@1 sings softly into a microphone*.
6. Make the parts one by one, like any other video.

Each part gets the lines that are sung in it, shown with a ♪ under its words. Lyrics that already have times, like
*[0:12.5] Come on home*, work right away. For a short clip you can also put the words in the part itself, in quotes:
*@1 sings "Come on home"*. Then that part uses only those. Pick another **language** next to Lyrics if they do not sing in
English.

The mouths follow the voice in the song. **The finished video plays your song and nothing else**, so there is no Sound
or Music to fill in, and a line somebody only says is not heard.

Turn **Sings** off on a part where nobody sings, like a shot of the crowd. The song still plays there.

A close-up shows the singing best. If you make a part longer, the parts after it are made again, because they now play over
other seconds of the song.

## New shot, or carry on

- **New shot** off: the part starts on the last frame before it and carries on.
- **New shot** on: the picture cuts to a new place or angle. Say what the new shot shows.

## Sound

- **Sound** under *The whole video* is heard in every part, so the background stays the same from one part to the next.
- A part has its own **Sound** line for when the place changes. Leave it empty and it uses the one for the whole video.
- **Music** is for the whole video. H3 makes up new music for each part, so for one tune from start to end add a
  **Song** and leave it on **Play under it**.

## Fix one part

- **Redo** makes a new take of that part. The arrows go back and forth between takes, and the one you leave on screen is
  the one in the video.
- **Seed** on a part is the number behind the take on screen. The same seed and words make the same take again, so note
  it down if you like one. Type another number for another take, or press **Redo** for a random one.
- An empty **Seed** follows the one under **More**: part 1 uses that number, part 2 the next one up, and so on.
- Change a line and only that part is made again, with the parts that carry on from it. A new shot in References stands
  alone, so changing the part before it does not touch it.
- Go back to the old words and the old take comes back. Nothing is made twice.
- **Stop** keeps every part that was done.

## Use a LoRA for one part only

Parts you have made stay when you change a LoRA, its strength or the model. Only what you make after that uses the new one.

1. Make the parts that come before, as always.
2. Add the LoRA, or change its strength, in the loader you already use.
3. Press **Make part 3**, or **Redo** on a part you already have.
4. Put the loader back before you make the next part.

A line under a part tells you when it was made with another LoRA or model than the one wired in now.

- Want the new LoRA in the whole video? Press **Redo all**.
- **Redo** a part in the middle, and the parts that carry on from it are made again too, because they start on its last
  frames. Put the loader back first if the LoRA is not meant for them.

## Change the exact prompt

In **References**, a line under your pictures says what is added to the prompt for you, such as *@1 same face, hair and
clothes*. You don't have to type that. If your line asks for something else, such as a red dress or no gloves, the
prompt tells H3 to follow your line. **See prompt** beside it opens the full prompt.

Press **Prompt** on a part to see what H3 really gets for it, word for word. Change it if you want more control:

- The button turns to **Own prompt**, and that part runs on what you typed. Its line and sounds, and *The whole video*,
  are not used for it any more. They turn grey to show that.
- **Back to my words** drops your changes. So does emptying the box.
- Seconds in a prompt can start early. A part that carries on first replays the end of the part before it, and that
  counts: the line under the box says where your part begins.
- The arrows show the prompt each older take was made with.
- In **References**, the pictures a part shows H3 are still picked by its line, not by your prompt. The first of them is
  `<Picture 1>` in the prompt.

## Let a text model write the lines

Connect a small text model, such as Qwen3-VL 8B, to **writer**. **Write the parts** turns your idea into one line for each
part. You read them first and pick **Use these**.

## If something looks wrong

- **The person changes over time.** Put the hair and clothes in The whole video, or use References with a picture.
- **The colours get harsher and the picture blotchy in a long video.** Its parts were made with an older version. Press
  **Redo all** and make them again.
- **The light flickers.** Say where steady light comes from, like *steady daylight from a window*, and redo the first
  part that flickers.
- **Thin lines or scratches over the picture.** Press **Redo** on that part.
- **It cuts where you did not ask.** The line goes somewhere the camera cannot see yet. Turn **New shot** on for it.
- **The mouth does not follow the song.** Put the words of the song in **Lyrics** with their times, ask for a close-up, or press
  **Redo**.
- **Somebody mouths the song who should not.** Say who sings, like *@1 sings*, or turn **Sings** off on that part.
- **It runs out of memory at the end of a part.** Turn **Low memory** on under **More**. The parts you have stay as they are.

## Technical details

- A part that carries on starts from the last 39 frames (1.6 seconds) of the one before, picture and sound.
  A new shot starts from 5 frames, enough to keep the people and the place.
- Those 39 frames are kept the way H3 made them, in a small file beside the take, so nothing is lost on the way to the next
  part. H3 also makes every part a little harsher than the one before. The studio measures that on the 39 frames both parts
  share, and takes it out of the new part.
- The finished video shows the last second of a part made again together with the part after it, so the two run into each
  other. **Play all** plays the takes as they are, so a join can look rougher there than in the finished video.
- New shots, and parts that carry on from a take made before this was added, start on the clip's own frames instead.
- With **They sing it**, H3 hears the stretch of the song that plays in each part, the 1.6 seconds it starts on included.
  The finished video plays the song file itself, not H3's copy of it, and fades out over the last second.
- A line of the lyrics goes to the part it is sung in the longest. A time with no words after it, like *[0:20]*, ends the line
  before it. Another word in a line makes only the part that sings it again.
- **As long as the song** adds parts of about 5 seconds, or longer ones when the song would need more than 24. A video holds
  about 5 minutes.
- It was tried on slow songs with one voice, in close-ups. Fast songs, rap and several voices at once are not tested.
- H3 makes lengths in steps of 17 frames at 24 a second, so 5 seconds can come out as 5.2. A part runs up to 15 seconds,
  or 13.4 when it carries on.
- Small is 832 × 480 and Large is 1344 × 768 for a wide video. On an RTX 5090, a 5 second part with two pictures took about
  25 seconds in Small and 66 in Large. Upscaling keeps the video as it is, so a small, blurry face stays blurry.
- **Speed** has to match the speed LoRA on your model. Auto expects the 8 step Turbo LoRA on `model` and the 6 step Pika
  LoRA on `ref_model`.
- Turbo runs 8 steps with H3's own shift of 12 for the picture and 3 for the sound.
- Takes are saved in ComfyUI's output folder under `h3_studio`, with their prompt in a small text file beside them. Empty
  that folder when a video is finished. The finished video is saved in the output folder itself.
- Another model, LoRA or strength leaves the parts you made as they are. Everything else that shapes a part, such as its
  words, seconds, seed or pictures, still makes it again.
- **Redo** uses a new seed, so a take with the new LoRA is a different take, not the same one with the LoRA added.
- Parts made before this was added do not say which LoRA they used. Open the project once with the LoRA they were made
  with, before you change it, and they stay too.
- Only the models a run needs are loaded. With every part made, none are.
- A run only asks for the files it uses. The loaders for **References** and **Write the parts** can stay red until you want
  those.
