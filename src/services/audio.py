import edge_tts
import logging
import os

logger = logging.getLogger(__name__)

class AudioService:
    def __init__(self):
        # Voice: en-US-AvaNeural (Friendly, modern AI voice)
        self.voice = "en-US-AvaNeural"
        self.output_file = "response.mp3"

    async def generate_audio(self, text: str) -> str:
        """Generates an MP3 file from text using Edge TTS."""
        try:
            communicate = edge_tts.Communicate(text, self.voice)
            await communicate.save(self.output_file)
            return self.output_file
        except Exception as e:
            logger.error(f"TTS Generation failed: {e}")
            return ""
