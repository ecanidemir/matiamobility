-- merge_shared_lots.sql: ayni (ad, urun) cift lot kayitlarini birlestir.
-- Kural: cok referansli kazanir, esitlikte TR (company 1), paylasimli varsa o.
-- SIRA: repoint -> sifir-kontrol -> sil -> sirketsizlestir. Tek transaction.
-- Calistirma (onayli): staging psql superuser.
BEGIN;

-- 1) cift gruplar
CREATE TEMP TABLE dup AS
SELECT name, product_id, array_agg(id ORDER BY id) AS ids
FROM stock_lot
GROUP BY name, product_id
HAVING count(*) > 1;

-- 2) referans sayimi (kalici + gecici M2O tablolar)
CREATE TEMP TABLE refcnt AS
SELECT lot, count(*) AS n FROM (
  SELECT lot_id AS lot FROM stock_move_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM stock_quant WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM stock_scrap WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM mrp_unbuild WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM product_value WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT finished_lot_id FROM matiamobility_lot_genealogy WHERE finished_lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT component_lot_id FROM matiamobility_lot_genealogy WHERE component_lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_qc_check WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_rework WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT repaired_lot_id FROM matiamobility_ncr_rework WHERE repaired_lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_rework_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT removed_lot_id FROM matiamobility_ncr_rework_line WHERE removed_lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_audit_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_wizard_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_manufacturing_produce_wizard_consumed_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_putaway_check_wizard_line WHERE lot_id IN (SELECT unnest(ids) FROM dup)
  UNION ALL SELECT lot_id FROM matiamobility_ncr_rework_consume_wizard WHERE lot_id IN (SELECT unnest(ids) FROM dup)
) t GROUP BY lot;

-- 3) eslesme: kaybeden -> kazanan
CREATE TEMP TABLE pairs AS
SELECT loser, winner FROM (
  SELECT s.id AS loser,
         first_value(s.id) OVER (
           PARTITION BY s.name, s.product_id
           ORDER BY (s.company_id IS NULL) DESC,
                    coalesce(r.n, 0) DESC,
                    s.company_id ASC NULLS LAST,
                    s.id ASC) AS winner
  FROM stock_lot s LEFT JOIN refcnt r ON r.lot = s.id
  WHERE (s.name, s.product_id) IN (SELECT name, product_id FROM dup)
) t WHERE loser <> winner;

-- 3a) kanarya: 261103 -> TR 3614 kazanmali, US 3731 tasinmali
DO $$
DECLARE v int;
BEGIN
  SELECT winner INTO v FROM pairs WHERE loser = 3731;
  IF v IS NOT NULL AND v IS DISTINCT FROM 3614 THEN
    RAISE EXCEPTION 'kanarya basarisiz: 3731 -> %, 3614 bekleniyordu', v;
  END IF;
END $$;

-- 4) repoint (tum M2O tablolar)
UPDATE stock_move_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE stock_quant SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE stock_scrap SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE mrp_unbuild SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE product_value SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_lot_genealogy SET finished_lot_id = p.winner FROM pairs p WHERE finished_lot_id = p.loser;
UPDATE matiamobility_lot_genealogy SET component_lot_id = p.winner FROM pairs p WHERE component_lot_id = p.loser;
UPDATE matiamobility_ncr_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_qc_check SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_ncr_rework SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_ncr_rework SET repaired_lot_id = p.winner FROM pairs p WHERE repaired_lot_id = p.loser;
UPDATE matiamobility_ncr_rework_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_ncr_rework_line SET removed_lot_id = p.winner FROM pairs p WHERE removed_lot_id = p.loser;
UPDATE matiamobility_ncr_audit_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_ncr_wizard_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_manufacturing_produce_wizard_consumed_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_putaway_check_wizard_line SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;
UPDATE matiamobility_ncr_rework_consume_wizard SET lot_id = p.winner FROM pairs p WHERE lot_id = p.loser;

-- 4b) repoint M2M rel tablolar (sadece varsa; bazi rel tablolar kaldirilmis
-- alanlardan kalma olabilir ve her DB'de bulunmayabilir)
DO $$
DECLARE
  rels text[][] := ARRAY[
    ['matia_mo_gen_lot_rel', 'lot_id'],
    ['matiamobility_mfg_consume_lot_rel', 'lot_id'],
    ['mrp_production_stock_lot_rel', 'stock_lot_id'],
    ['matiamobility_ncr_rework_removed', 'lot_id']
  ];
  r text[];
BEGIN
  FOREACH r SLICE 1 IN ARRAY rels LOOP
    IF EXISTS (SELECT 1 FROM pg_tables
               WHERE schemaname = 'public' AND tablename = r[1]) THEN
      EXECUTE format('UPDATE %I AS t SET %I = p.winner '
                     'FROM pairs p WHERE t.%I = p.loser',
                     r[1], r[2], r[2]);
    END IF;
  END LOOP;
END $$;

-- 5) sifir-kontrol: kaybedende referans kalmamali (M2O + M2M rel)
DO $$
DECLARE
  c int;
  rels text[][] := ARRAY[
    ['matia_mo_gen_lot_rel', 'lot_id'],
    ['matiamobility_mfg_consume_lot_rel', 'lot_id'],
    ['mrp_production_stock_lot_rel', 'stock_lot_id'],
    ['matiamobility_ncr_rework_removed', 'lot_id']
  ];
  r text[];
  c2 int;
BEGIN
  SELECT count(*) INTO c FROM (
    SELECT lot_id AS lot FROM stock_move_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM stock_quant WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM stock_scrap WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM mrp_unbuild WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM product_value WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT finished_lot_id FROM matiamobility_lot_genealogy WHERE finished_lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT component_lot_id FROM matiamobility_lot_genealogy WHERE component_lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_qc_check WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_rework WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT repaired_lot_id FROM matiamobility_ncr_rework WHERE repaired_lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_rework_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT removed_lot_id FROM matiamobility_ncr_rework_line WHERE removed_lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_audit_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_wizard_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_manufacturing_produce_wizard_consumed_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_putaway_check_wizard_line WHERE lot_id IN (SELECT loser FROM pairs)
    UNION ALL SELECT lot_id FROM matiamobility_ncr_rework_consume_wizard WHERE lot_id IN (SELECT loser FROM pairs)
  ) t;
  -- M2M rel tablolar (varsa; kaldirilmis alanlardan kalma olabilir)
  FOREACH r SLICE 1 IN ARRAY rels LOOP
    IF EXISTS (SELECT 1 FROM pg_tables
               WHERE schemaname = 'public' AND tablename = r[1]) THEN
      EXECUTE format('SELECT count(*) FROM %I WHERE %I IN (SELECT loser FROM pairs)',
                     r[1], r[2]) INTO c2;
      c := c + coalesce(c2, 0);
    END IF;
  END LOOP;
  IF c > 0 THEN
    RAISE EXCEPTION 'kaybedenlerde % referans kaldi, durdu', c;
  END IF;
END $$;

-- 6) sil + sirketsizlestir
DELETE FROM stock_lot WHERE id IN (SELECT loser FROM pairs);
UPDATE stock_lot SET company_id = NULL WHERE id IN (SELECT winner FROM pairs);

-- 7) rapor
SELECT (SELECT count(*) FROM pairs) AS birlesen_grup;
SELECT count(*) AS paylasimli_lot FROM stock_lot WHERE company_id IS NULL;
SELECT count(*) AS kalan_cift FROM (
  SELECT name, product_id FROM stock_lot GROUP BY name, product_id HAVING count(*) > 1
) t;

COMMIT;
