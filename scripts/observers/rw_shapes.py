"""Reviewed exact canonical statements in the RW captures. No pattern fallback."""
RW={
 'b012b3cf38050ad735196d2cd673a673c367ef92fcb4dea8e9c35965f68c1d30':('write','INSERT INTO anchors ... ON CONFLICT DO UPDATE (upsert)','insert'),
 '1b9313ffb7abcaa55787d0b6b0c042fc713bf44bd60499d311f4ca77dc1692ad':('write','INSERT INTO graph_types ... ON CONFLICT DO NOTHING (metadata write attempt)','insert'),
 'fb0b2a157e9ca2468bc9d1937267c6687a7946e9cf455e3ce6f566aa6a8d1c6b':('payload','RWAnchor by known id, selected props and version',''),
 'b3422314f886e1990eef3f0363e4079231cd3768b675db2b2efc2f531627b6f9':('write','UPDATE anchors WHERE id and version','update')}
