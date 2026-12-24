//! Transcription prompt composition.
//!
//! Ported from Python `build_enhanced_prompt()` (main.py:771): the built-in
//! formatting rules + the EN/BN language instruction. On top of that, the
//! user's *custom instructions* (config `custom_instructions`) are appended
//! as a final, explicitly highest-priority section — the user requirement
//! at the heart of the rewrite. Both providers (Kilo and Gemini) send the
//! identical composed prompt.

use crate::config::Language;

/// Built-in formatting rules shared by both languages (sections 1-5).
const FORMATTING_RULES: &str = r#"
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
   - ABSOLUTELY REQUIRED: Each numbered item MUST be on a SEPARATE LINE with actual line breaks (\n)
   - WRONG: "1. Item 2. Item 3. Item"
   - CORRECT: "1. Item\n2. Item\n3. Item"
   - Example: "I need to do three things check email write code and test"
     becomes EXACTLY: "I need to do three things:
     1. Check email
     2. Write code
     3. Test it"
   - Each list item starts on a new line, never on the same line as the number or previous item

4. VERBAL CORRECTIONS:
   - CRITICAL: Handle self-corrections by REMOVING the incorrect part and keeping ONLY the final corrected version
   - Remove phrases like: "no sorry", "wait actually", "I mean", "no no", "actually", "correction"
   - Example: "Call John, no sorry, call Jane" becomes ONLY "Call Jane."
   - Example: "I made coffee. No, actually, I made tea" becomes ONLY "I made tea."
   - Example: "It will cost ten dollars. Wait, actually, it will cost fifteen" becomes ONLY "It will cost fifteen dollars."
   - When you hear correction phrases, DELETE everything before them and keep only what comes after

5. PROGRAMMING TERMINOLOGY:
   - Properly capitalize technical terms: API, JSON, HTTP, REST, SQL, XML, etc.
   - Recognize and format code-related terms correctly
   - Keep variable/function names as spoken (with proper capitalization)

Apply these rules intelligently to produce clean, professional output.
"#;

/// The language-specific instruction appended after the rules.
fn language_instruction(language: Language) -> &'static str {
    if language.is_bengali() {
        "\nLANGUAGE: Bengali (\u{09ac}\u{09be}\u{0982}\u{09b2}\u{09be})\n\n\
Generate a transcript of the speech following the formatting rules above.\n\
Output ONLY in grammatically correct Bengali.\n\
If you hear any language other than Bengali, translate it to Bengali.\n\
Do not include any explanatory text, notes, or labels - only the transcript itself.\n"
    } else {
        "\nLANGUAGE: English\n\n\
Generate a transcript of the speech following the formatting rules above.\n\
Output ONLY in grammatically correct English.\n\
If you hear any language other than English, translate it to English.\n\
Do not include any explanatory text, notes, or labels - only the transcript itself.\n"
    }
}

/// Compose the full transcription prompt.
///
/// * built-in formatting rules (sections 1-5)
/// * language instruction
/// * `custom_instructions` (when non-blank) as section 6, marked as the
///   highest priority so user wishes win over the built-in rules.
///
/// With no custom instructions the output is byte-compatible with the
/// Python prompt — no behavior change for existing users.
pub fn compose_prompt(language: Language, custom_instructions: Option<&str>) -> String {
    let mut prompt = String::from(FORMATTING_RULES);
    prompt.push_str(language_instruction(language));
    if let Some(custom) = custom_instructions.map(str::trim).filter(|c| !c.is_empty()) {
        prompt.push_str(&format!(
            "\n6. USER CUSTOM INSTRUCTIONS (HIGHEST PRIORITY):\n\
   - The user has provided the additional instructions below.\n\
   - Apply them even if they conflict with the rules above.\n\
   - User instructions:\n\
{custom}\n"
        ));
    }
    prompt
}

#[cfg(test)]
mod tests {
    use super::*;

    const CUSTOM_MARKER: &str = "6. USER CUSTOM INSTRUCTIONS (HIGHEST PRIORITY):";

    #[test]
    fn without_custom_matches_builtin_only() {
        let p = compose_prompt(Language::English, None);
        assert!(p.contains("FORMATTING RULES"));
        assert!(p.contains("LANGUAGE: English"));
        assert!(!p.contains(CUSTOM_MARKER));
    }

    #[test]
    fn bengali_mode_uses_bengali_language_block() {
        let p = compose_prompt(Language::Bengali, None);
        assert!(p.contains("LANGUAGE: Bengali"));
        assert!(!p.contains("LANGUAGE: English"));
    }

    #[test]
    fn custom_instructions_appended_as_section_six() {
        let p = compose_prompt(Language::English, Some("Always address me as Sir"));
        assert!(p.contains(CUSTOM_MARKER));
        assert!(p.contains("Always address me as Sir"));
        // Custom section comes last, after the language instruction.
        let lang_pos = p.find("LANGUAGE: English").unwrap();
        let custom_pos = p.find(CUSTOM_MARKER).unwrap();
        assert!(custom_pos > lang_pos);
    }

    #[test]
    fn custom_instructions_work_in_both_languages() {
        for lang in [Language::English, Language::Bengali] {
            let p = compose_prompt(lang, Some("Use bullet points only"));
            assert!(p.contains(CUSTOM_MARKER));
            assert!(p.contains("Use bullet points only"));
        }
    }

    #[test]
    fn blank_custom_instructions_treated_as_unset() {
        let p = compose_prompt(Language::English, Some("   \n\t "));
        assert!(!p.contains(CUSTOM_MARKER));
    }

    #[test]
    fn builtin_rules_present_verbatim() {
        let p = compose_prompt(Language::English, None);
        // Verbal correction example from the Python prompt.
        assert!(p.contains("Call John, no sorry, call Jane"));
        assert!(p.contains("PROGRAMMING TERMINOLOGY"));
    }
}
