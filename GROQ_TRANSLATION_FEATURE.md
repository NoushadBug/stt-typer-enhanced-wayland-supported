# Groq Translation Mode Implementation

## Summary
Added automatic translation mode to Groq provider that transcribes Bengali audio and outputs English text.

## How It Works

### Translation Mode (Groq only)
When enabled via `groq.translation_mode = true`:
1. The audio file is processed by Groq's `/audio/translations` endpoint
2. Source language is set to "bn" (Bengali)
3. Output is always in English (as per Groq's translation behavior)

### Standard Transcription Mode
When disabled (`translation_mode = false`, default):
1. Audio is processed by `/audio/transcriptions` endpoint
2. Output matches the selected language (e.g., Bengali, English)
3. Includes language parameter in the request

## Implementation Details

### Changes Made

1. **config.rs**
   - Added `translation_mode: bool` field to `GroqConfig`
   - Set to `false` by default

2. **groq.rs**
   - Added `source_language: Option<String>` field to `GroqProvider`
   - Added `with_source_language()` builder method
   - Updated `endpoint()` to use `/audio/translations` when translation mode is enabled
   - Updated `build_multipart_body()` to accept and pass `source_language` parameter
   - Updated `transcribe()` to pass `source_language` to multipart builder

3. **session.rs**
   - Modified Groq provider setup to pass Bengali source language when:
     - Translation mode is enabled (`cfg.groq.translation_mode`)
     - Bengali is selected as the main language

## Usage Example

### Config.toml
```toml
[groq]
enabled = true
api_key = "gsk_..."
translation_mode = true  # Enable translation mode
```

### When To Use
- **Translation mode**: Speak in Bengali, get English text (useful for non-Bengali typists)
- **Standard mode**: Speak in Bengali, get Bengali text (useful for Bengali speakers)

## Technical Notes
- Groq's translations endpoint always returns English, regardless of source language
- The language parameter tells Groq what language the audio *is* in, not what it should be translated *to*
- This matches Groq's documented behavior: the endpoint "translates audio to English"

## Testing
- All 68 tests pass
- Existing integration tests pass
- No breaking changes to existing functionality
