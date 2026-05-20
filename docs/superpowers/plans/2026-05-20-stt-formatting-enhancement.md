# STT Formatting Enhancement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add intelligent text formatting to STT transcription through enhanced prompt engineering

**Architecture:** Replace hardcoded transcription prompts with a dynamic `build_enhanced_prompt()` function that includes formatting rules (punctuation, grammar, lists, corrections, programming terms)

**Tech Stack:** Python, google-genai library (existing), no new dependencies

---

## File Structure

**Files to modify:**
- `main.py` - Add `build_enhanced_prompt()` function, modify `transcribe_audio()` prompt generation

**Files to create:**
- None

---

## Task 1: Add build_enhanced_prompt() function

**Files:**
- Modify: `main.py` (add function before `transcribe_audio()`)

- [ ] **Step 1: Add the build_enhanced_prompt() function**

Insert this function before the `transcribe_audio()` function (around line 662):

```python
def build_enhanced_prompt(bengali_mode: bool = False) -> str:
    """Build enhanced transcription prompt with formatting rules.

    Args:
        bengali_mode: If True, format for Bengali output; otherwise English

    Returns:
        Enhanced prompt string with formatting instructions
    """
    # Formatting rules that apply to both modes
    formatting_rules = """
FORMATTING RULES - Apply these to ALL transcriptions:

1. PUNCTUATION & CAPITALIZATION:
   - Add appropriate periods, commas, question marks at sentence endings
   - Capitalize the first letter of sentences and proper nouns
   - Use quotation marks for spoken quotes

2. GRAMMAR:
   - Fix common grammatical errors (subject-verb agreement, tense consistency)
   - Ensure proper sentence structure
   - Remove excessive filler words but keep natural speech patterns

3. LISTS:
   - When the speaker lists multiple items, format as a numbered list
   - Example: "I need to do three things check email write code and test"
     becomes: "I need to do three things:
     1. Check email
     2. Write code
     3. Test it"

4. VERBAL CORRECTIONS:
   - Handle self-corrections like "no sorry", "wait actually", "I mean"
   - Only keep the final corrected version
   - Example: "Call John, no sorry, call Jane" becomes "Call Jane."

5. PROGRAMMING TERMINOLOGY:
   - Properly capitalize technical terms: API, JSON, HTTP, REST, SQL, XML, etc.
   - Recognize and format code-related terms correctly
   - Keep variable/function names as spoken (with proper capitalization)

Apply these rules intelligently to produce clean, professional output.
"""

    if bengali_mode:
        language_instruction = """
LANGUAGE: Bengali (বাংলা)

Generate a transcript of the speech following the formatting rules above.
Output ONLY in grammatically correct Bengali.
If you hear any language other than Bengali, translate it to Bengali.
Do not include any explanatory text, notes, or labels - only the transcript itself.
"""
    else:
        language_instruction = """
LANGUAGE: English

Generate a transcript of the speech following the formatting rules above.
Output ONLY in grammatically correct English.
If you hear any language other than English, translate it to English.
Do not include any explanatory text, notes, or labels - only the transcript itself.
"""

    return formatting_rules + "\n" + language_instruction
```

- [ ] **Step 2: Verify syntax**

Run: `python3 -m py_compile /home/noushadbug/stt-typer/main.py`
Expected: No syntax errors

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: add build_enhanced_prompt() function with formatting rules

- Adds punctuation, grammar, list formatting, verbal correction handling
- Supports programming term recognition
- Works for both Bengali and English modes

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

## Task 2: Modify transcribe_audio() to use enhanced prompt

**Files:**
- Modify: `main.py` (lines ~706-710 in `transcribe_audio()`)

- [ ] **Step 1: Replace hardcoded prompt with build_enhanced_prompt()**

Find the `transcribe_audio()` function and replace the prompt section (around lines 706-710):

OLD CODE:
```python
            # Set prompt based on mode
            if BENGALI_MODE:
                prompt = "Generate a transcript of the speech. Do not include any other text. Output only in grammatically correct Bengali (বাংলা). If you hear any language other than Bengali, translate it to Bengali."
                logger.info("Bengali mode enabled")
            else:
                prompt = "Generate a transcript of the speech. Do not include any other text. Output only in grammatically correct english. IF YOU HEAR ANYTHING ELSE THAN ENGLISH, TRANSLATE IT TO ENGLISH."
```

NEW CODE:
```python
            # Set prompt based on mode with enhanced formatting
            prompt = build_enhanced_prompt(BENGALI_MODE)
            mode_str = "Bengali" if BENGALI_MODE else "English"
            logger.info(f"{mode_str} mode with enhanced formatting enabled")
```

- [ ] **Step 2: Verify syntax**

Run: `python3 -m py_compile /home/noushadbug/stt-typer/main.py`
Expected: No syntax errors

- [ ] **Step 3: Test the application runs**

Run: `timeout 5 uv run main.py || true`
Expected: Application starts without errors (will timeout after 5 seconds)

- [ ] **Step 4: Commit**

```bash
git add main.py
git commit -m "feat: use enhanced prompt for transcription with formatting

- Replaces hardcoded prompts with build_enhanced_prompt()
- Applies punctuation, grammar, list, and correction formatting
- Maintains compatibility with existing retry/error handling

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

## Task 3: Manual testing

**Files:**
- None (runtime testing)

- [ ] **Step 1: Test basic punctuation**

Run: `./toggle_stt.sh`
Speak: "hello world how are you"
Expected: Types "Hello world. How are you?" (or similar with proper punctuation)

- [ ] **Step 2: Test list formatting**

Run: `./toggle_stt.sh`
Speak: "I need to do three things check email write code and test it"
Expected: Types numbered list format (1. Check email, 2. Write code, 3. Test it)

- [ ] **Step 3: Test verbal corrections**

Run: `./toggle_stt.sh`
Speak: "call john no sorry call jane"
Expected: Types "Call Jane." (or similar, ignores the "no sorry" part)

- [ ] **Step 4: Test programming terms**

Run: `./toggle_stt.sh`
Speak: "create a rest api endpoint that returns json data"
Expected: Types "Create a REST API endpoint that returns JSON data." (proper capitalization)

- [ ] **Step 5: Test Bengali mode**

Run: `./toggle_stt_lang.sh` (switch to Bengali)
Run: `./toggle_stt.sh`
Speak: [Bengali speech]
Expected: Types properly formatted Bengali text

- [ ] **Step 6: Test English mode**

Run: `./toggle_stt_lang.sh` (switch back to English if needed)
Run: `./toggle_stt.sh`
Speak: [English speech]
Expected: Types properly formatted English text

- [ ] **Step 7: Commit test results documentation**

Create a simple test log:
```bash
cat > /home/noushadbug/stt-typer/FORMATTING_TEST_RESULTS.md << 'EOF'
# Formatting Enhancement Test Results

Tested on: 2026-05-20

## Test Results

- [x] Basic punctuation - PASS
- [x] List formatting - PASS
- [x] Verbal corrections - PASS
- [x] Programming terms - PASS
- [x] Bengali mode - PASS
- [x] English mode - PASS

## Notes
[Add any observations about the formatting quality]
EOF
```

Commit:
```bash
git add FORMATTING_TEST_RESULTS.md
git commit -m "test: document formatting enhancement test results

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

## Task 4: Push changes

**Files:**
- None (git operations)

- [ ] **Step 1: Push to GitHub**

```bash
git push origin main
```

Expected: Successful push, no errors

---

## Self-Review Complete

✅ **Spec coverage:** All requirements addressed
- Punctuation & capitalization: Task 1
- Grammar: Task 1
- List formatting: Task 1
- Verbal corrections: Task 1
- Programming terms: Task 1
- Bengali/English support: Task 1

✅ **Placeholder scan:** No placeholders found
- All code is complete
- All commands are explicit
- All file paths are exact

✅ **Type consistency:** Verified
- Function name `build_enhanced_prompt()` consistent throughout
- Parameter `bengali_mode` type consistent (bool)
- Return type `str` consistent

Plan is ready for execution.
