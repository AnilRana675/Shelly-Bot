import os
import asyncio
import logging
from dotenv import load_dotenv
from src.bot import ShellyBot

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("Main")

# Load Environment Variables
load_dotenv()

def validate_env() -> bool:
    """Validates that all required environment variables are present."""
    required_vars = [
        "DISCORD_BOT_TOKEN",
        "GOOGLE_API_KEY",
        "MONGODB_URI",
        "REDIS_URL"
    ]
    
    missing = [var for var in required_vars if not os.getenv(var)]
    
    if missing:
        logger.error(f"Missing required environment variables: {', '.join(missing)}")
        logger.error("Please check your .env file and ensure all required variables are set.")
        return False
    
    logger.info("All required environment variables are present.")
    return True

def main():
    # Validate environment variables first
    if not validate_env():
        logger.error("Environment validation failed. Exiting.")
        return
    
    token = os.getenv("DISCORD_BOT_TOKEN")

    bot = ShellyBot()
    
    # Load Cogs (will be empty for now)
    bot.load_extensions()

    try:
        bot.run(token)
    except Exception as e:
        logger.error(f"Failed to start bot: {e}")

if __name__ == "__main__":
    main()
