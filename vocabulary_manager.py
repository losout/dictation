
import json
import os
import difflib

class VocabularyManager:
    """
    Manages a local dictionary for fast text replacement and user habit learning.
    """
    def __init__(self, filepath="user_vocabulary.json"):
        self.filepath = filepath
        self.corrections = {}
        self.load()

    def load(self):
        """Loads corrections from the JSON file."""
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.corrections = data.get("corrections", {})
            except Exception as e:
                print(f"Error loading vocabulary: {e}")
                self.corrections = {}
        else:
            self.corrections = {}

    def save(self):
        """Saves corrections to the JSON file."""
        data = {
            "corrections": self.corrections,
            "meta": "OmniDictate User Vocabulary"
        }
        try:
            with open(self.filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving vocabulary: {e}")

    def apply_corrections(self, text: str) -> str:
        """
        Applies all known corrections to the text.
        Simple string replacement implementation (case-insensitive key match).
        """
        # Sort keys by length (descending) to prevent partial replacements (e.g., replace 'TensorFlow' before 'Tensor')
        sorted_keys = sorted(self.corrections.keys(), key=len, reverse=True)
        
        # Case insensitive replacement strategy can be complex, 
        # for now we do a simple pass. 
        # Improving this to be token-based or regex-based is possible.
        for wrong in sorted_keys:
            correct = self.corrections[wrong]
            # Simple case-insensitive replacement
            pattern = re.compile(re.escape(wrong), re.IGNORECASE)
            text = pattern.sub(correct, text)
            
        return text

    def add_correction(self, wrong: str, correct: str):
        """Adds a new correction rule."""
        if not wrong or not correct:
            return
        self.corrections[wrong.strip()] = correct.strip()
        self.save()

    def remove_correction(self, wrong: str):
        """Removes a correction rule."""
        if wrong in self.corrections:
            del self.corrections[wrong]
            self.save()

    def learn_from_correction(self, original_text: str, corrected_text: str):
        """
        Analyses the difference between original and corrected text to learn new rules.
        Uses SequenceMatcher to find changed blocks.
        """
        s = difflib.SequenceMatcher(None, original_text, corrected_text)
        for tag, i1, i2, j1, j2 in s.get_opcodes():
            if tag == 'replace':
                wrong_segment = original_text[i1:i2]
                correct_segment = corrected_text[j1:j2]
                # Heuristic: only learn if segments are short phrases (e.g. < 5 words)
                if len(wrong_segment.split()) < 5:
                    print(f"Learning: '{wrong_segment}' -> '{correct_segment}'")
                    self.add_correction(wrong_segment, correct_segment)
