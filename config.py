from dataclasses import dataclass
import os

from dotenv import load_dotenv
load_dotenv()

@dataclass
class Config:
    bot_token: str
    bm_token: str


def load_config() -> Config:
    return Config(
        bot_token=os.getenv("BOT_TOKEN"),
        bm_token=os.getenv("BM_TOKEN"),
    )
