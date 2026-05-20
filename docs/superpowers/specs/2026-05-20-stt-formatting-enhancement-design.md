# STT Formatting Enhancement Design

**Date:** 2026-05-20
**Author:** AI Assistant
**Status:** Approved

## Overview

Enhance the STT Typer application with intelligent text formatting through prompt engineering. This adds punctuation, grammar correction, list formatting, verbal correction handling, and programming term recognition - all within a single API call using an enhanced transcription prompt.

## Goals

- Provide clean, formatted output without additional latency
- Support both English and Bengali transcription modes
- Handle common speech patterns (lists, corrections, hesitations)
- Recognize and properly format programming terminology
- Maintain existing error handling and retry logic

## Non-Goals

- Window/application detection (removed for simplicity)
- Separate post-processing API calls
- User-customizable formatting profiles
- Real-time formatting preview

## Architecture

### Current Flow
```
Record → Transcribe (basic prompt) → Type
```

### Enhanced Flow
```
Record → Transcribe (enhanced prompt) → Type
```

The only change is the prompt sent to the Gemini API. No new components or API calls.

## Components

### 1. Prompt Builder Function

**Location:** `main.py` - new function

**Responsibilities:**
- Build enhanced transcription prompt with formatting rules
- Pre-pend formatting instructions before existing transcription instruction
- Support language mode (Bengali/English)

**Signature:**
```python
def build_enhanced_prompt(bengali_mode: bool = False) -> str:
    """Build enhanced transcription prompt with formatting rules."""
```

### 2. Enhanced Transcription Call

**Location:** `main.py` - modify `transcribe_audio()` function

**Changes:**
- Replace hardcoded prompt with `build_enhanced_prompt()`
- No other logic changes

### 3. Formatting Rules

**Location:** `main.py` - constant string or config

**Rules include:**

#### Punctuation & Capitalization
- Add periods at sentence endings
- Capitalize first letter of sentences
- Use appropriate commas and question marks

#### Grammar
- Fix common grammatical errors
- Ensure subject-verb agreement
- Proper tense usage

#### List Formatting
- Convert spoken lists to numbered format
- Example: "I will do A B C and then X Y" → "I will do:
  1. A
  2. B
  3. C
  Then I will do:
  4. X
  5. Y"

#### Verbal Corrections
- Handle "no sorry", "wait actually", "I mean", etc.
- Example: "I will do X, no sorry, I will do Y" → "I will do Y"

#### Programming Terms
- Recognize and properly format technical terms
- Examples: API, JSON, HTTP, variable names, function names
- Maintain proper capitalization (API not api, JSON not json)

## Data Flow

```
1. User speaks (same as before)
   ↓
2. Audio recorded (same as before)
   ↓
3. Build enhanced prompt:
   - Formatting rules (NEW)
   - Existing transcription instruction
   - Language mode (Bengali/English)
   ↓
4. Send to Gemini API (same API call, better prompt)
   ↓
5. Receive formatted transcription (NEW: already formatted)
   ↓
6. Type text (same as before)
```

## Error Handling

No new error handling needed. Existing mechanisms handle:
- API errors (403, 429, 500, etc.)
- Rate limiting
- Model failures
- API key rotation

If enhanced prompt causes issues, same fallback applies.

## Testing

### Test Scenarios

1. **Basic punctuation**
   - Input: "hello world how are you"
   - Expected: "Hello world. How are you?"

2. **List formatting**
   - Input: "I need to do three things check email write code and test it"
   - Expected: "I need to do three things:
     1. Check email
     2. Write code
     3. Test it"

3. **Verbal corrections**
   - Input: "call john no sorry call jane"
   - Expected: "Call Jane."

4. **Programming terms**
   - Input: "create a rest api endpoint that returns json data"
   - Expected: "Create a REST API endpoint that returns JSON data."

5. **Bengali mode**
   - Input: [Bengali speech]
   - Expected: Properly formatted Bengali text

6. **English mode**
   - Input: [English speech]
   - Expected: Properly formatted English text

### Testing Method

1. Run `./toggle_stt.sh`
2. Speak each test scenario
3. Verify output formatting
4. Compare to current (unformatted) output if needed

## Implementation Notes

### Files to Modify
- `main.py` - Add `build_enhanced_prompt()` function, modify `transcribe_audio()`

### Files to Create
- None

### Dependencies
- None (uses existing `google-genai` library)

### Backwards Compatibility
- Can be toggled via config if needed
- Existing functionality preserved if prompt builder returns empty string

## Future Enhancements (Out of Scope)

- Application context-aware formatting
- User-customizable formatting profiles
- Formatting rules configuration file
- Real-time formatting preview
- Multiple formatting styles (formal, casual, technical)
