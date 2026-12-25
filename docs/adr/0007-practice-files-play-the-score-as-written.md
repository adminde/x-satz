# 0007. Practice files play the score as written unless the band configures them

Date: 2026-12-24
Amended: 2026-12-25

## Status

Accepted

## Context

X-Satz writes practice files from the same MusicXML export the scores are engraved from, so
that the musical director exports a piece only once: an MP3 of the band, one practice file
per part in which the other parts are softer, and the same for a group of parts.

For the reference piece the director also exported a version made only for playback.
Comparing both exports measure by measure, through MuseScore's MIDI export of both, showed:

- The brass of the band are B flat instruments that read in C. Dorico exports them as
  instruments in C, so MuseScore plays them a whole tone too high, and the sousaphone also an
  octave too high. A transposition in the copy makes MuseScore play the director's pitches.
- The playback version counts in "1 – 2 – 1 2 3 4" in a bar of its own and shifts the bar
  numbers by one. The director's audio exports count in the same way, with clicks about as
  loud as the music. In one bar it has dynamics the engraving version lacks.
- Everything else that differs is engraving.

The group mixes the director made by hand for four pieces, measured by the gain of their MP3
frames, follow the full mix where the group plays and lie about 20 dB below it where only
other parts play, so they are made like practice files.

What was not collected: the director's own MIDI files, the balance of the director's practice
mix in decibels, and whether the missing dynamics belong into the engraved score.

MuseScore 4.7.6 on the command line, tested with the reference piece:

- It writes MIDI with one track per staff at sounding pitch, all percussion on one channel,
  and MP3 with the sounds of a SoundFont, by default MS Basic, which ships with MuseScore
  under the MIT licence. A conversion job with several MP3s crashed it, so every MP3 takes a
  run of its own.
- The mixer settings inside MuseScore's file reach the audio export, not the MIDI export.
  They choose the sound of a part by SoundFont and preset, its volume, its reverb and the
  master volume, and MuseScore plays MS Basic without a warning when a SoundFont is missing.
  Its command line gives no times of the bars, but the MIDI it exports holds the tempo
  changes as it plays them.
- The drum keys of the kit entries of the engraving are no General MIDI sounds, so a hi-hat
  played as a bass drum. With General MIDI keys and the instrument named on every note,
  MuseScore plays General MIDI drum sounds.
- Of eight short sounds tried as count-in, the maintainer chose the sticks at forte. A
  count-in from the first beat of the metre puts a short pickup on a downbeat, and in
  compound metre slow clicks on every second eighth fell across the dotted beats.
- Other parts 6 dB softer in an audio practice mix were too little contrast for the
  maintainer. MS Basic follows velocity a little more steeply than General MIDI players.
- Two parts that play a unison with the same samples add up to 6 dB louder than one, where
  two players add about 3 dB, and they partly cancel each other: two trombones of one
  SoundFont sounded quacking where they share notes. A note can be left out of MuseScore's
  playback.
- The whole band mixed above full scale at the loud end, by up to 2.4 times. The master
  volume lowers the whole mix exactly.

Free sound libraries were compared by ear, the maintainer judging. The brass of the Sonatina
Symphonic Orchestra was preferred over MS Basic, but its samples swell into a note and its
horn and trumpet section fade in, which the maintainer preferred cut back. Its licence allows
music production but is no free software licence. Others were not preferred, and MuseSounds
are not free software and were not tried.

The maintainer decided that X-Satz plays a score as written by default: no transposition, no
count-in, MS Basic. Everything that turned the engraving export into the director's playback
is a setting of the band.

## Decision

We will write the practice files from a sounding copy of the prepared MusicXML, imported once
into MuseScore. The copy always gives every percussion instrument its General MIDI sound, and
marks the notes that parts with the same samples play in unison. When the settings of the
band ask for them, it transposes the parts by their instrument sound and adds a count-in
"1 – 2 – 1 2 3 4" that falls in the metre of the music: dotted beats in compound metre,
counted on through a pickup up to its first note, in bars that are not counted so that bar
numbers stay those of the parts. Music that starts on the first beat gets two bars of
count-in, and the first carries the tempo of the first bar.

We will write an MP3 of the band and one practice MP3 per part and per group, in which the
other parts play softer by a configured number of decibels and the count-in plays at its
level. Of every unison only one part sounds: in a practice file the own one, in a group mix
one of the group. Every MP3 of a piece gets the same master volume, which lowers the peak of
the band to just below full scale and never raises a quieter piece, so that all files keep
their level against each other. A sound that the band wants shaped plays from a copy of its
SoundFont in which only the start of the samples and the fade-in of the envelopes change.

On request we will write MIDI files as well: the band, and per part and per group a copy with
the velocities of the other parts scaled to sound as much softer in a General MIDI player.

Every MP3 carries the time at which every bar starts and a chapter at every rehearsal mark,
named after the mark and the section title beside it, so that a player can start from a bar
and find the songs of a medley. The chapters are standard ID3 chapters, the bars a list of
their own, because many players list every chapter and a hundred bars would bury the marks. A
mark on the first bar starts its chapter at the beginning, so that it holds the count-in.
Music that repeats or jumps gets no times, because a bar then plays at two times.

With the times go the tempo marks as the score writes them, each with its note value, so that
a player can show the tempo in beats per minute and let a musician set a slower one. The
tempo MuseScore plays between two marks, in a ritardando for example, is not written down,
nor is a change that the score marks with words alone.

Sounds, transpositions, count-in, softness and reverb are settings of the band, by instrument
sound with the most specific entry winning, or by part. A family of instruments passes its
sound on to its instruments, which may change it, and a family with instruments of its own
but no program is no sound itself, because an automatic choice can be silent. The example
settings hold the playback worked out for the reference piece. X-Satz ships no SoundFont, and
the dynamics the playback version has are not derived but belong into the score the director
exports.

## Consequences

The director exports a piece once. Without settings the files sound as the score is written,
and a band whose brass play in B flat gets its own pitches from its settings. Another band
writes its own.

Every MP3 takes a MuseScore run of its own, plus one to measure the peak, and a piece without
repeats one more for the times of its bars. Lower velocities change loudness and timbre of
most SoundFonts. Players that ignore ID3 chapters show the MP3 as before. Starting from a bar
needs a player that reads the times, such as the one of the Nextcloud app.

A SoundFont named in the settings has to be installed in MuseScore on every machine that
renders, and a missing one is not reported by MuseScore. A non-free SoundFont is a choice of
the band, not a dependency of X-Satz. The mixer settings are not a documented interface of
MuseScore, so every update is checked by listening. A unison of parts sounds as one part,
softer than two players, while the MIDIs keep every note. The settings are not checked
against the instrument sounds of a score, so an entry that never matches has no effect.

## Amendments

- 2026-12-25: The MP3s carry the tempo marks of the score beside the times of the bars, so that
  a player can set the tempo in beats per minute. Approved by the maintainer.
