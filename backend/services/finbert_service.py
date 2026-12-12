
import torch
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification
)


# --------------------------------------------------
# 1. MODEL CONFIGURATION
# --------------------------------------------------

MODEL_NAME = "ProsusAI/finbert"

BATCH_SIZE = 16
MAX_LENGTH = 512

LABEL_MAPPING = {
    0: "positive",
    1: "negative",
    2: "neutral"
}


# --------------------------------------------------
# 2. FINBERT SERVICE
# --------------------------------------------------

class FinBERTService:

    def __init__(self):

        print("Loading original pretrained FinBERT...")

        self.device = torch.device("cpu")

        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL_NAME
        )

        self.model = AutoModelForSequenceClassification.from_pretrained(
            MODEL_NAME
        )

        self.model.to(self.device)
        self.model.eval()

        print("FinBERT loaded successfully.")
        print("Device:", self.device)


    # --------------------------------------------------
    # 3. INTERNAL PREDICTION METHOD
    # --------------------------------------------------

    def _predict_batch(self, texts: list[str]) -> list[dict]:

        if not texts:
            return []

        inputs = self.tokenizer(
            texts,
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=MAX_LENGTH
        )

        inputs = {
            key: value.to(self.device)
            for key, value in inputs.items()
        }

        with torch.inference_mode():

            outputs = self.model(**inputs)

            probabilities = torch.softmax(
                outputs.logits,
                dim=1
            )

        results = []

        for probability in probabilities:

            scores = {
                LABEL_MAPPING[index]: round(
                    float(probability[index].item()),
                    4
                )
                for index in range(len(probability))
            }

            predicted_sentiment = max(
                scores,
                key=scores.get
            )

            results.append({
                "sentiment": predicted_sentiment,
                "confidence": scores[predicted_sentiment],
                "sentiment_scores": scores,
                "model_name": MODEL_NAME
            })

        return results


    # --------------------------------------------------
    # 4. SINGLE TEXT SENTIMENT ANALYSIS
    # --------------------------------------------------

    def analyze_sentiment(self, text: str) -> dict:

        if not isinstance(text, str) or not text.strip():

            raise ValueError(
                "Input text cannot be empty."
            )

        results = self._predict_batch([text])

        return results[0]


    # --------------------------------------------------
    # 5. BATCH SENTIMENT ANALYSIS
    # --------------------------------------------------

    def analyze_batch(
        self,
        texts: list[str],
        batch_size: int = BATCH_SIZE
    ) -> list[dict]:

        if not isinstance(texts, list):

            raise TypeError(
                "Input must be a list of text strings."
            )

        if (
            not isinstance(batch_size, int)
            or isinstance(batch_size, bool)
            or batch_size < 1
        ):

            raise ValueError(
                "Batch size must be a positive integer."
            )

        if not texts:
            return []

        for index, text in enumerate(texts):

            if not isinstance(text, str) or not text.strip():

                raise ValueError(
                    f"Invalid or empty text at index {index}."
                )

        all_results = []

        for start in range(0, len(texts), batch_size):

            batch_texts = texts[
                start:start + batch_size
            ]

            batch_results = self._predict_batch(
                batch_texts
            )

            all_results.extend(batch_results)

        return all_results


# --------------------------------------------------
# 6. CREATE REUSABLE MODEL INSTANCE
# --------------------------------------------------

finbert_service = FinBERTService()


# --------------------------------------------------
# 7. PUBLIC HELPER FUNCTIONS
# --------------------------------------------------

def analyze_financial_sentiment(text: str) -> dict:

    return finbert_service.analyze_sentiment(text)


def analyze_financial_sentiment_batch(
    texts: list[str],
    batch_size: int = BATCH_SIZE
) -> list[dict]:

    return finbert_service.analyze_batch(
        texts,
        batch_size
    )
