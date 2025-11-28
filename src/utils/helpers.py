"""
Utility helper functions for the Discord bot.
"""
import disnake


def map_activity_type(activity_type: str) -> disnake.ActivityType:
    """
    Maps string activity type to Discord ActivityType enum.
    
    Args:
        activity_type: String representation of activity type
                      (playing, listening, watching, competing)
    
    Returns:
        Discord ActivityType enum, defaults to watching if unknown
    """
    mapping = {
        "playing": disnake.ActivityType.playing,
        "listening": disnake.ActivityType.listening,
        "competing": disnake.ActivityType.competing,
        "watching": disnake.ActivityType.watching
    }
    return mapping.get(activity_type.lower(), disnake.ActivityType.watching)
