"""Offline acceptance checks: complete class dictionary, preserved historical rules."""
import unittest
import white_specific_skills as specific
import druid_helm_query as druid
import class_offhand_query as offhand
import blue_helmet_query as bluehelm
import blue_weapon_query as weapon
import helmet_runeword_query as helmets
import shield_runeword_query as shields
import item_affixes
from skill_ui_groups import group_for

class SkillPool024(unittest.TestCase):
    def test_skill_names_and_historical_counts(self):
        for family in ('warlock','paladin','barbarian','druid','necromancer'):
            with self.subTest(family=family):
                self.assertEqual([len(group) for _,group in specific.GROUPS[family]],[10]*3)
                self.assertEqual(len(set(specific.names(family))),30)
        self.assertEqual(len(druid.SKILL_CHOICES),30)
        self.assertEqual(len(druid.HISTORICAL_COUNTS),11)
        self.assertEqual(druid.HISTORICAL_COUNTS['狼怒'],12)
        self.assertNotIn('黑暗傀儡',specific.names('necromancer'))
        self.assertIn('黑暗傀儡',{r['name'] for r in offhand.NECRO_CANDIDATE_DATA['items']})

    def test_existing_and_new_title_aliases(self):
        self.assertEqual(druid.skill_levels('3渡鸦 1野性狂暴'),{'渡鸦':3,'野性狂暴':1})
        self.assertEqual(druid.plus3_skills('3撞锤/猛槌 2飓风装甲'),['猛槌'])
        self.assertEqual(offhand.plus3_skills('+3至束缚恶魔 任务2孔','warlock_book'),['束缚恶魔'])
        self.assertEqual(offhand.skill_levels('3吸引 2骨灵 3邪爆','necro_head'),{'致命吸引':3,'骨魂':2,'尸体爆炸':3})
        self.assertEqual(specific.levels('paladin','3天泉'),{'天堂之拳':3})

    def test_query_new_skill_matches(self):
        r=druid.evaluate_rows([{'title':'3渡鸦 3孔','price':'1'}],druid.DruidHelmetQuerySettings(primary_skill='渡鸦',socket_mode='天然3孔'))
        self.assertEqual(len(r['groups']['matched']),1)
        for family,title,skill in [('warlock_book','3死亡印记 2孔','死亡印记'),('necro_head','保存完好的头骨 3伤害加深 2孔','伤害加深')]:
            r=offhand.evaluate_rows([{'title':title,'price':'1'}],offhand.ClassOffhandQuerySettings(family=family,primary_skill=skill,socket_mode='天然2孔'))
            self.assertEqual(len(r['groups']['matched']),1)

    def test_related_layers_share_complete_names(self):
        self.assertEqual(len(bluehelm.STAFF_SKILLS['barbarian']),30)
        self.assertEqual(len(bluehelm.STAFF_SKILLS['druid']),30)
        self.assertEqual(bluehelm._staff_values('3渡鸦 1野性狂暴','druid'),{'staff:渡鸦':3,'staff:野性狂暴':1})
        for category in ('法杖','手杖','权杖','匕首'):
            self.assertEqual(len(weapon.EXTRA_STAFF[category]),30)
        self.assertEqual(group_for('专注','staff:专注','barbarian'),'战斗技能')
        self.assertEqual(group_for('专注','concentration','paladin'),'攻击性灵气')
        self.assertEqual(len(helmets.BARBARIAN_SKILLS),30)
        self.assertEqual(len(helmets.DRUID_SKILLS),30)
        self.assertEqual(shields._skills('3伤害加深','necro_head'),{'伤害加深':3})
        for kind,slot,sub in [('head','offhand',''),('grim','offhand',''),('pelt','helmet',''),('phlm','helmet',''),('scep','weapon','权杖')]:
            defs=item_affixes._specific_skill_definitions({'item_type':kind},slot,sub)
            self.assertEqual(len(defs),30)
