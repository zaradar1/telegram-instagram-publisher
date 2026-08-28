# Telegram to Instagram Publisher

Railway worker that publishes Telegram media to Instagram using the official Instagram Graph API.

- Telegram photos become Instagram photo posts.
- Telegram videos become Instagram Reels.
- Telegram captions become Instagram captions.
- Cloudinary provides the public media URL Instagram requires.

## Railway variables

Required:

- `BOT_TOKEN`: Telegram BotFather token.
- `IG_ACCESS_TOKEN`: Instagram Graph API access token.
- `IG_USER_ID`: Instagram professional account ID.
- `CLOUDINARY_URL`: Cloudinary connection URL.

Optional:

- `GRAPH_VERSION`: Graph API version, default `v22.0`.
- `PUBLISH_TIMEOUT`: Reel processing timeout in seconds, default `900`.

## Meta setup

Use an Instagram Professional account connected to a Facebook Page. Create a Meta app with Instagram Graph API access and grant the token permissions required for content publishing. Set the account ID and long-lived access token as Railway variables.

## Deploy

Create a Railway service from this repository. Railway runs `python main.py`. Send `/help`, then send an image or video to the bot. The message caption is used as the Instagram caption.

Instagram must be able to fetch the Cloudinary URL. Do not use a private Railway filesystem URL. Keep all tokens in Railway Variables and never commit `.env`.
