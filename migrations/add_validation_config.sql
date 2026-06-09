-- Add validation_config column to sensitive_rules_default table
ALTER TABLE sensitive_rules_default ADD COLUMN IF NOT EXISTS validation_config TEXT;

-- Example validation_config values for existing rules:

-- For PHONE rule:
-- {"type": "phone", "valid_prefixes": ["130", "131", "132", "133", "134", "135", "136", "137", "138", "139", "145", "146", "147", "148", "149", "150", "151", "152", "153", "155", "156", "157", "158", "159", "165", "166", "167", "170", "171", "172", "173", "174", "175", "176", "177", "178", "180", "181", "182", "183", "184", "185", "186", "187", "188", "189", "191", "198", "199"]}

-- For ID_CARD rule:
-- {"type": "id_card"}

-- For BANK_CARD rule:
-- {"type": "bank_card"}