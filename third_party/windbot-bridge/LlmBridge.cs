// failproof-arcade: LLM decision bridge for WindBot Ignite (AGPL-3.0, like the rest of WindBot).
//
// When WINDBOT_BRIDGE=host:port is set, every decision the duel engine asks this
// player for is sent as one JSON line to that socket, and the reply line is the
// choice. The payload contains ONLY what this seat legitimately knows: WindBot's
// Duel model is built from the messages the server sends this player, and the
// server already hides the opponent's hand, set cards and deck.
//
// Wire format (newline-delimited JSON):
//   bot -> env : {"type":"ask","kind":"idle|battle|select_card|tribute|chain|effect_yn|yes_no|option|position","state":{...},"req":{...}}
//   env -> bot : {"choice": <int> | [<int>...] }
//   bot -> env : {"type":"event","event":"win|turn|replay|lp", ...}   (no reply)
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using WindBot.Game.AI;
using YGOSharp.OCGWrapper.Enums;

namespace WindBot.Game
{
    public static class LlmBridge
    {
        static TcpClient _client;
        static StreamReader _reader;
        static StreamWriter _writer;
        static readonly object _lock = new object();
        static Dictionary<long, string> _hintNames;

        public static bool Enabled => !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("WINDBOT_BRIDGE"));

        static void Connect()
        {
            if (_client != null) return;
            var hp = Environment.GetEnvironmentVariable("WINDBOT_BRIDGE").Split(':');
            _client = new TcpClient();
            _client.Connect(hp[0], int.Parse(hp[1]));
            var s = _client.GetStream();
            _reader = new StreamReader(s, new UTF8Encoding(false));
            _writer = new StreamWriter(s, new UTF8Encoding(false)) { AutoFlush = true, NewLine = "\n" };
        }

        public static void Event(string name, JsonObject data)
        {
            if (!Enabled) return;
            lock (_lock)
            {
                Connect();
                data["type"] = "event";
                data["event"] = name;
                _writer.WriteLine(data.ToJsonString());
            }
        }

        static JsonNode Ask(GameAI ai, string kind, JsonObject req)
        {
            lock (_lock)
            {
                Connect();
                var msg = new JsonObject { ["type"] = "ask", ["kind"] = kind, ["state"] = State(ai.Duel), ["req"] = req };
                _writer.WriteLine(msg.ToJsonString());
                string line = _reader.ReadLine();
                if (line == null) throw new IOException("bridge closed");
                return JsonNode.Parse(line)["choice"];
            }
        }

        // ---------------------------------------------------------------- state

        static string Pos(int p)
        {
            if ((p & (int)CardPosition.FaceUpAttack) != 0) return "face-up attack";
            if ((p & (int)CardPosition.FaceDownAttack) != 0) return "face-down attack";
            if ((p & (int)CardPosition.FaceUpDefence) != 0) return "face-up defense";
            if ((p & (int)CardPosition.FaceDownDefence) != 0) return "face-down defense";
            return "";
        }

        static string Kind(ClientCard c)
        {
            if (c.HasType(CardType.Monster)) return "monster";
            if (c.HasType(CardType.Spell)) return "spell";
            if (c.HasType(CardType.Trap)) return "trap";
            return "unknown";
        }

        public static JsonObject Card(ClientCard c)
        {
            if (c == null) return null;
            bool known = c.Id != 0;
            var o = new JsonObject
            {
                ["code"] = c.Id,
                ["name"] = known ? (c.Name ?? c.Id.ToString()) : "(unknown face-down card)",
                ["location"] = c.Location.ToString(),
                ["zone"] = c.Sequence,
                ["controller"] = c.Controller == 0 ? "me" : "opponent",
            };
            if (c.Location == CardLocation.MonsterZone || c.Location == CardLocation.SpellZone)
                o["position"] = Pos(c.Position);
            if (known)
            {
                o["card_type"] = Kind(c);
                if (c.HasType(CardType.Monster))
                {
                    o["atk"] = c.Attack; o["def"] = c.Defense;
                    if (c.HasType(CardType.Xyz)) o["rank"] = c.Rank;
                    else if (c.HasType(CardType.Link)) o["link"] = c.LinkCount;
                    else o["level"] = c.Level;
                    o["attribute"] = ((CardAttribute)c.Attribute).ToString();
                    var subs = new List<string>();
                    foreach (CardType t in new[] { CardType.Normal, CardType.Effect, CardType.Fusion, CardType.Ritual, CardType.Synchro, CardType.Xyz, CardType.Link, CardType.Tuner, CardType.Pendulum })
                        if (c.HasType(t)) subs.Add(t.ToString());
                    o["subtypes"] = new JsonArray(subs.Select(x => (JsonNode)x).ToArray());
                    if (c.Location == CardLocation.MonsterZone) o["attacked_this_turn"] = c.Attacked;
                    if (c.Overlays != null && c.Overlays.Count > 0) o["materials"] = c.Overlays.Count;
                }
                else
                {
                    var subs = new List<string>();
                    foreach (CardType t in new[] { CardType.QuickPlay, CardType.Continuous, CardType.Equip, CardType.Field, CardType.Counter, CardType.Ritual })
                        if (c.HasType(t)) subs.Add(t.ToString());
                    o["subtypes"] = new JsonArray(subs.Select(x => (JsonNode)x).ToArray());
                }
                if (c.Disabled != 0) o["negated"] = true;
            }
            return o;
        }

        static JsonArray Cards(IEnumerable<ClientCard> cs) =>
            new JsonArray(cs.Where(c => c != null).Select(c => (JsonNode)Card(c)).ToArray());

        static JsonObject Side(ClientField f, bool me)
        {
            return new JsonObject
            {
                ["lp"] = f.LifePoints,
                ["hand"] = me ? Cards(f.Hand) : null,
                ["hand_count"] = f.Hand.Count,
                ["monsters"] = Cards(f.MonsterZone),
                ["spells_traps"] = Cards(f.SpellZone),
                ["graveyard"] = Cards(f.Graveyard),
                ["banished"] = Cards(f.Banished),
                ["deck_count"] = f.Deck.Count,
                ["extra_deck_count"] = f.ExtraDeck.Count,
                ["extra_deck"] = me ? Cards(f.ExtraDeck) : null,
            };
        }

        public static JsonObject State(Duel d)
        {
            return new JsonObject
            {
                ["turn"] = d.Turn,
                ["turn_player"] = d.Player == 0 ? "me" : "opponent",
                ["phase"] = d.Phase.ToString(),
                ["me"] = Side(d.Fields[0], true),
                ["opponent"] = Side(d.Fields[1], false),
                ["chain"] = Cards(d.CurrentChain),
            };
        }

        public static string HintName(long hint)
        {
            if (_hintNames == null)
            {
                _hintNames = new Dictionary<long, string>();
                foreach (var f in typeof(HintMsg).GetFields(BindingFlags.Public | BindingFlags.Static))
                {
                    try { var v = Convert.ToInt64(f.GetValue(null)); if (!_hintNames.ContainsKey(v)) _hintNames[v] = f.Name; } catch { }
                }
            }
            return _hintNames.TryGetValue(hint, out var n) ? n : ("hint " + hint);
        }

        static JsonObject Opt(int id, string action, ClientCard c, long desc = -1)
        {
            var o = new JsonObject { ["id"] = id, ["action"] = action };
            if (c != null) o["card"] = Card(c);
            if (desc >= 0) { o["desc"] = desc; o["effect_index"] = (int)(desc & 0xfffff); o["effect_of_code"] = desc >> 20; }
            return o;
        }

        static int IntChoice(JsonNode n, int fallback)
        {
            try { if (n is JsonArray a) return a.Count > 0 ? (int)a[0] : fallback; return (int)n; } catch { return fallback; }
        }

        static List<int> ListChoice(JsonNode n)
        {
            var r = new List<int>();
            try { if (n is JsonArray a) foreach (var x in a) r.Add((int)x); else if (n != null) r.Add((int)n); } catch { }
            return r;
        }

        // ------------------------------------------------------------ decisions

        public static MainPhaseAction Idle(GameAI ai, MainPhase main)
        {
            var opts = new JsonArray();
            var acts = new List<MainPhaseAction>();
            void Add(string action, ClientCard c, MainPhaseAction a, long desc = -1) { opts.Add(Opt(acts.Count, action, c, desc)); acts.Add(a); }
            foreach (var c in main.SummonableCards) Add("normal_summon", c, new MainPhaseAction(MainPhaseAction.MainAction.Summon, c.ActionIndex));
            foreach (var c in main.SpecialSummonableCards) Add("special_summon", c, new MainPhaseAction(MainPhaseAction.MainAction.SpSummon, c.ActionIndex));
            foreach (var c in main.ReposableCards) Add("change_position", c, new MainPhaseAction(MainPhaseAction.MainAction.Repos, c.ActionIndex));
            foreach (var c in main.MonsterSetableCards) Add("set_monster", c, new MainPhaseAction(MainPhaseAction.MainAction.SetMonster, c.ActionIndex));
            foreach (var c in main.SpellSetableCards) Add("set_spell_trap", c, new MainPhaseAction(MainPhaseAction.MainAction.SetSpell, c.ActionIndex));
            for (int i = 0; i < main.ActivableCards.Count; i++)
            {
                var c = main.ActivableCards[i]; var desc = main.ActivableDescs[i];
                Add("activate", c, new MainPhaseAction(MainPhaseAction.MainAction.Activate, c.ActionActivateIndex[desc]), desc);
            }
            if (main.CanBattlePhase) Add("go_to_battle_phase", null, new MainPhaseAction(MainPhaseAction.MainAction.ToBattlePhase));
            if (main.CanEndPhase) Add("end_turn", null, new MainPhaseAction(MainPhaseAction.MainAction.ToEndPhase));
            var choice = IntChoice(Ask(ai, "idle", new JsonObject { ["options"] = opts }), acts.Count - 1);
            if (choice == -99) { ai.BridgeSurrender(); choice = acts.Count - 1; }
            if (choice < 0 || choice >= acts.Count) choice = acts.Count - 1;
            return acts[choice];
        }

        public static BattlePhaseAction Battle(GameAI ai, BattlePhase b)
        {
            var opts = new JsonArray();
            var acts = new List<BattlePhaseAction>();
            void Add(string action, ClientCard c, BattlePhaseAction a, long desc = -1) { opts.Add(Opt(acts.Count, action, c, desc)); acts.Add(a); }
            foreach (var c in b.AttackableCards)
            {
                var o = Opt(acts.Count, "attack", c);
                o["can_direct_attack"] = c.CanDirectAttack;
                opts.Add(o); acts.Add(new BattlePhaseAction(BattlePhaseAction.BattleAction.Attack, c.ActionIndex));
            }
            for (int i = 0; i < b.ActivableCards.Count; i++)
                Add("activate", b.ActivableCards[i], new BattlePhaseAction(BattlePhaseAction.BattleAction.Activate, b.ActivableCards[i].ActionIndex), b.ActivableDescs[i]);
            if (b.CanMainPhaseTwo) Add("go_to_main_phase_2", null, new BattlePhaseAction(BattlePhaseAction.BattleAction.ToMainPhaseTwo));
            if (b.CanEndPhase) Add("end_turn", null, new BattlePhaseAction(BattlePhaseAction.BattleAction.ToEndPhase));
            var choice = IntChoice(Ask(ai, "battle", new JsonObject { ["options"] = opts }), acts.Count - 1);
            if (choice < 0 || choice >= acts.Count) choice = acts.Count - 1;
            return acts[choice];
        }

        public static IList<ClientCard> SelectCards(GameAI ai, string kind, IList<ClientCard> cards, int min, int max, long hint, bool cancelable)
        {
            var opts = new JsonArray();
            for (int i = 0; i < cards.Count; i++) opts.Add(Opt(i, "pick", cards[i]));
            var req = new JsonObject { ["options"] = opts, ["min"] = min, ["max"] = max, ["hint"] = HintName(hint), ["cancelable"] = cancelable };
            var picks = ListChoice(Ask(ai, kind, req)).Where(i => i >= 0 && i < cards.Count).Distinct().ToList();
            if (picks.Count == 0 && cancelable) return new List<ClientCard>();
            var sel = picks.Take(max).Select(i => cards[i]).ToList();
            for (int i = 0; sel.Count < min && i < cards.Count; i++) if (!sel.Contains(cards[i])) sel.Add(cards[i]);
            return sel;
        }

        public static int Chain(GameAI ai, IList<ClientCard> cards, IList<long> descs, bool forced)
        {
            var opts = new JsonArray();
            for (int i = 0; i < cards.Count; i++) opts.Add(Opt(i, "activate", cards[i], descs[i]));
            if (!forced) opts.Add(Opt(cards.Count, "do_not_chain", null));
            var c = IntChoice(Ask(ai, "chain", new JsonObject { ["options"] = opts, ["forced"] = forced }), forced ? 0 : cards.Count);
            if (c >= 0 && c < cards.Count) return c;
            return forced ? 0 : -1;
        }

        public static bool EffectYn(GameAI ai, ClientCard card, long desc)
        {
            var req = new JsonObject { ["question"] = "Activate this card's effect?", ["card"] = Card(card), ["desc"] = desc, ["effect_index"] = (int)(desc & 0xfffff),
                ["options"] = new JsonArray(Opt(0, "yes", null), Opt(1, "no", null)) };
            return IntChoice(Ask(ai, "effect_yn", req), 0) == 0;
        }

        public static bool YesNo(GameAI ai, long desc)
        {
            var req = new JsonObject { ["desc"] = desc, ["effect_index"] = (int)(desc & 0xfffff), ["effect_of_code"] = desc >> 20,
                ["options"] = new JsonArray(Opt(0, "yes", null), Opt(1, "no", null)) };
            return IntChoice(Ask(ai, "yes_no", req), 0) == 0;
        }

        public static int Option(GameAI ai, IList<long> options)
        {
            var opts = new JsonArray();
            for (int i = 0; i < options.Count; i++) { var o = Opt(i, "option", null, options[i]); opts.Add(o); }
            var c = IntChoice(Ask(ai, "option", new JsonObject { ["options"] = opts }), 0);
            return c >= 0 && c < options.Count ? c : 0;
        }

        public static CardPosition Position(GameAI ai, int cardId, IList<CardPosition> positions)
        {
            var opts = new JsonArray();
            for (int i = 0; i < positions.Count; i++) opts.Add(new JsonObject { ["id"] = i, ["action"] = "position", ["position"] = Pos((int)positions[i]) });
            var name = YGOSharp.OCGWrapper.NamedCard.Get(cardId)?.Name ?? cardId.ToString();
            var c = IntChoice(Ask(ai, "position", new JsonObject { ["options"] = opts, ["card_code"] = cardId, ["card_name"] = name }), 0);
            return c >= 0 && c < positions.Count ? positions[c] : positions[0];
        }
    }
}
