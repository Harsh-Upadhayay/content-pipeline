# The agent: Claude Code (on the Claude Pro plan, via CLAUDE_CODE_OAUTH_TOKEN)
# plus the scheduler script and the two prompts. Full (not slim) Bookworm for
# curl, which the prompts use to stage files in the browser's file drop.
FROM node:22.23.4-bookworm

ARG CLAUDE_CODE_VERSION=2.1.332
RUN npm install -g --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && npm cache clean --force

COPY run.sh /agent/run.sh
COPY prompts/ /agent/prompts/
ENV HOME=/home/node
CMD ["sh", "/agent/run.sh"]
