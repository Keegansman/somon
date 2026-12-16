# Códice Tático do SOMON

Use estas fichas para descrever o kit e as respostas táticas. Quantidades de ouro, atributos e passivas dos itens vêm do Data Dragon do patch que o SOMON carregou.

## Arquivos

- `manifest.json` registra `schema`, `revision`, `updated_at` em UTC, `patch` e `files`. Cada entrada de `files` informa `size` em bytes e `sha256` em hexadecimal dos bytes UTF-8 publicados.
- `meta/rules.json` organiza o manual em `rules` com `id`, `text` e, quando aplicável, `counter_tags`.
- `champions/*.json` contém fichas com `id`, `name`, `roles`, `damage_type`, `damage_note`, `playstyle`, `power_windows`, `threats`, `counter_tags`, `avoid_tags` e `how_to_beat`. Registre cada ID uma vez, no arquivo da primeira rota de `roles`, e liste as demais rotas observadas na mesma ficha. As rotas são `top`, `jungle`, `mid`, `adc` e `support`. `aliases` é opcional. Use `ad` ou `ap` para a ameaça predominante e `mixed` quando as duas importarem. Preencha `early`, `mid` e `late` apenas com janelas sustentadas pelas fontes.
- `items/items.json` lista itens completos e botas com `id`, `name`, `role_tags`, `summary`, `buy_when` e `avoid_when`. Uma ficha descreve a função. A disponibilidade para compra continua sujeita ao modo, ao patch e ao saneador da build.
- `runes/runes.json` lista `id`, `name`, `tree`, `use_when`, `avoid_when` e `when_tags`. As tags associam a runa às ameaças ou respostas correspondentes. O ID precisa existir no catálogo ativo.

## Tags oficiais

| Campo | Valores |
| --- | --- |
| `threats` | `crit`, `burst`, `healing`, `tank`, `cc`, `poke`, `shield`, `dps`, `stealth`, `mobility` |
| `counter_tags`, `avoid_tags` | `armor`, `mr`, `anti_crit`, `grievous`, `stasis`, `tenacity`, `anti_tank`, `anti_shield`, `spell_shield` |
| `role_tags` | As tags de resposta acima, além de `hybrid_defense`, `burst`, `dps` e `utility` |
| `when_tags` | Tags de ameaça e de resposta |

Use `avoid_tags` somente para defesa inadequada quando o perfil for a única ameaça. Uma composição mista pode justificar armadura e resistência mágica.

## Publicação

As fichas iniciais cruzam `web/champion-profiles.json`, o catálogo local de campeões, rotas dos snapshots locais de meta e dados oficiais do Data Dragon 16.24.1. O texto editorial de rota expressa uma tendência de kit.

Antes de publicar uma alteração, incremente `revision`, ajuste `updated_at` e recalcule o tamanho e o SHA-256 de cada arquivo listado. Publique a revisão inteira no mesmo commit. O download usa HTTPS no caminho oficial do repositório e ativa somente uma revisão completa que passe pela validação dos arquivos.
