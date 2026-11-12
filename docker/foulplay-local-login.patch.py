# Applied at image build: when FP_LOCAL_LOGIN=1, skip the HTTP assertion call to
# play.pokemonshowdown.com and log in directly (the local server runs --no-security).
import re, sys
p = sys.argv[1]; s = open(p).read()
s = s.replace('''    async def login(self):
        logger.info("Logging in...")
        client_id, challstr = await self.get_id_and_challstr()
''', '''    async def login(self):
        logger.info("Logging in...")
        client_id, challstr = await self.get_id_and_challstr()
        import os
        if os.environ.get("FP_LOCAL_LOGIN") == "1":
            await self.send_message("", ["/trn " + self.username + ",0,"])
            await asyncio.sleep(1)
            return self.username
''')
assert 'FP_LOCAL_LOGIN' in s
open(p, "w").write(s)
