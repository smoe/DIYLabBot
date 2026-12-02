"""Photo-informed facade, wood doors, open guards and grade remain one source."""
import copy
import math
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import building_doors
import building_stack as model
import building_exterior as exterior

class ExteriorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=model.load()
        # Exercise the exterior recipe independently of optional room demolition.
        cls.s['sources'].pop('furnishings',None)
        cls.s['sources'].pop('laboratories',None)
        cls.p=model.parameters(cls.s);cls.d=model.interfaces(cls.s,cls.p);cls.e=model.expanded(cls.s,cls.p)

    def test_lawn_is_a_thin_green_surface_at_eg_grade(self):
        ext=self.d['exterior'];self.assertEqual(ext['grade_z_mm'],0);self.assertEqual(ext['terrain_bottom_mm'],-20)
        self.assertEqual(len(ext['terrain_body_ids']),1);self.assertEqual(len(self.d['levels']),5)
        for name in ext['terrain_body_ids']:
            body=next(b for b in self.e['bodies'] if b['id']==name)
            self.assertEqual(body['appearance']['color'],'#559447')
            shape=next(o['shape'] for o in self.e['operations'] if o['body']==name and o['action']=='create')
            self.assertEqual(shape['size'][2],20)
            self.assertEqual(shape['origin'][2]+shape['size'][2],0)
        self.assertFalse(ext['dimensions_measured']);self.assertFalse(ext['safety_qualified'])

    def test_front_replaces_only_scoped_placeholder_walls_and_is_not_an_opaque_screen(self):
        ext=self.d['exterior'];names={b['id'] for b in self.e['bodies']}
        self.assertNotIn('OG1__Wall_W108',names);self.assertNotIn('EG__Wall_EW074',names)
        self.assertIn('KG__Wall_W049',names)
        glass=[b for b in self.e['bodies'] if b['id'] in ext['glass_body_ids']]
        self.assertGreater(len(glass),24);self.assertTrue(all(b['appearance']['opacity']==.2 for b in glass))
        self.assertTrue(any(o['action']=='cut' and o['id'].endswith('_Entrance') for o in self.e['operations']))
        self.assertTrue(any(o['body']==ext['frame_body_id'] and o['action']=='join' for o in self.e['operations']))
        self.assertGreater(len(ext['frame_body_ids']),10)
        self.assertTrue(all(o['action']=='create' for o in self.e['operations'] if o['body'] in {n for n in ext['frame_body_ids'] if n.startswith('Foyer')}-{ext['frame_body_id']}))

    def test_external_stair_glazing_spans_the_aligned_front_to_the_roof(self):
        exposed = self.s['exterior']['fire_stair_glazing']
        canonical = model.level_plan(self.s, 'OG3')
        wall = next(wall for wall in canonical['walls'] if wall['id'] == exposed['upper_wall'])
        start, end = sorted(canonical['vertices'][wall[key]] for key in ('start', 'end'))
        length = math.dist(start, end)
        scale = self.p['display_scale']
        direction = [(b-a)/length for a,b in zip(start,end)]
        bodies = {body['id']: body for body in self.e['bodies']}
        ext = self.d['exterior']
        glass = {name for name in ext['glass_body_ids'] if '__FireStairFacade_' in name}
        frame = {name for name in ext['frame_body_ids'] if '__FireStairFacade_' in name}
        self.assertEqual(len(glass), 4*exposed['bay_count'])
        for name in glass:
            self.assertEqual(bodies[name]['role'], 'concept_fire_stair_glass')
            self.assertEqual(bodies[name]['appearance']['opacity'], self.s['exterior']['glass_opacity'])
        previous_top = ext['grade_z_mm']
        for level in self.d['levels']:
            prefix = level['id'] + '__FireStairFacade_'
            shapes = {op['body'].removeprefix(prefix): op['shape'] for op in self.e['operations']
                      if op['body'].startswith(prefix) and op['body'] in glass | frame}
            if level['id'] == 'KG':
                self.assertFalse(shapes)
                continue
            sill, head = shapes.pop('Sill'), shapes.pop('Head')
            self.assertAlmostEqual(sill['offset'], previous_top)
            previous_top = head['offset'] + head['depth']
            intervals = []
            for shape in shapes.values():
                self.assertAlmostEqual(shape['offset'], sill['offset'] + sill['depth'])
                self.assertAlmostEqual(shape['offset'] + shape['depth'], head['offset'])
                along = [sum((coord-origin*scale)*axis for coord,origin,axis in zip(point,start,direction))
                         for point in shape['points']]
                intervals.append((min(along), max(along)))
            edge = 0
            for lo, hi in sorted(intervals):
                self.assertAlmostEqual(lo, edge)
                edge = hi
            self.assertAlmostEqual(edge, length*scale)
            self.assertNotIn(level['id']+'__Wall_'+wall['id'], bodies)
        self.assertAlmostEqual(previous_top, ext['facade_top_mm'])
        self.assertEqual(self.d['circulation']['external_stairs'][0]['ground_exit']['neighbor_area'], 'R0_022')
        self.assertIn('EG__D0_022', ext['door_leaves'])

    def test_stair_glazing_rejects_a_boundary_shared_with_the_building(self):
        selected = copy.deepcopy(self.s)
        selected['exterior']['fire_stair_glazing']['ground_wall'] = 'EW092'
        with self.assertRaisesRegex(ValueError, 'outer stair edge'):
            model.interfaces(selected, self.p)

    def test_door_materials_and_native_aperture_witnesses(self):
        ext=self.d['exterior'];doors=[b for b in self.e['bodies'] if b['id'] in ext['door_leaves'].values()]
        _, catalog = building_doors.load(self.s['exterior']['doors'])
        delivery_leaves = {ext['door_leaves'][opening] for opening in ('EG__D0_004', 'EG__D0_004_North')}
        glass_leaves = {ext['door_leaves'][level + '__D3_021_018'] for level in ('OG1', 'OG2', 'OG3')}
        glass_leaves.add(ext['door_leaves']['OG3__D3_002_001'])
        glass = catalog['materials']['glass']
        self.assertGreater(len(doors),100)
        for body in doors:
            if body['id'].startswith('KG__'):
                self.assertEqual(body['role'],'concept_open_steel_room_door')
            elif body['id'] in delivery_leaves:
                self.assertEqual(body['role'], 'concept_open_steel_room_door')
                self.assertEqual(body['appearance'], {'color': catalog['materials']['steel']['color'], 'opacity': 1})
            elif body['id'] in {'EG__DoorLeaf_D0_013','EG__DoorLeaf_D0_013_Exterior'}:
                self.assertEqual(body['appearance'],{'color':'#172530','opacity':1})
                self.assertEqual(body['role'],'concept_open_blue_black_steel_room_door')
            elif body['id'] in glass_leaves:
                self.assertEqual(body['role'],'concept_open_glass_room_door')
                self.assertEqual(body['appearance'],{'color':glass['color'],'opacity':glass['opacity']})
            else:
                self.assertEqual(body['appearance']['color'],self.s['exterior']['door_color'])
        witnesses={p['target_body'] for p in self.d['opening_probes'] if p['id'].startswith('LeafClear_')}
        self.assertEqual(witnesses,set(ext['door_leaves'].values()))
        self.assertFalse(set(ext['omitted_body_ids']) & {p['target_body'] for p in self.d['opening_probes']})

    def test_open_guards_have_posts_hand_rail_and_four_separate_horizontal_bars(self):
        ext=self.d['exterior']
        self.assertEqual({(group['level_id'],group['boundary']) for group in ext['guard_groups']},
                         {(level,wall) for level in ['OG1','OG2','OG3'] for wall in ['W068','W106','W065']})
        for group in ext['guard_groups']:
            operations=[o for o in self.e['operations'] if o['body'] in group['body_ids']]
            self.assertTrue(all(o['action']=='create' for o in operations))
            self.assertEqual(sum('_Bar' in o['body'] for o in operations),4)
            self.assertEqual(sum('_Handrail' in o['body'] for o in operations),1)
            self.assertTrue(all(o['shape']['depth']<=1100 for o in operations))
        self.assertNotIn('OG1__Wall_W106',{b['id'] for b in self.e['bodies']})

    def test_vertical_variant_recomputes_site_front_and_guards(self):
        p=model.parameters(self.s,{'clear_height_mm':3500,'slab_thickness_mm':200});d=model.interfaces(self.s,p)
        self.assertEqual(d['exterior']['terrain_bottom_mm'],-20)
        self.assertEqual(d['exterior']['facade_top_mm'],14800)
        self.assertEqual(d['exterior']['grade_z_mm'],0)

    def test_kitchen_window_addition_is_bound_to_og1_only(self):
        selected=copy.deepcopy(self.s)
        selected['exterior']['side_window_walls_by_level']={'OG1':['W005']}
        added=model.interfaces(selected,self.p)['exterior']
        groups=[group for group in added['side_window_groups'] if group['wall']=='W005']
        self.assertEqual([(group['level_id'],group['target_body']) for group in groups],
                         [('OG1','OG1__Wall_W005')])
        self.assertTrue(any(probe['target_body']=='OG1__Wall_W005' for probe in added['window_probes']))
        baseline=copy.deepcopy(selected)
        baseline['exterior'].pop('side_window_walls_by_level')
        before=model.interfaces(baseline,self.p)['exterior']
        self.assertEqual([group for group in added['side_window_groups'] if group['level_id']!='OG1'],
                         [group for group in before['side_window_groups'] if group['level_id']!='OG1'])

    def test_invalid_level_window_additions_are_rejected(self):
        for additions in ({'KG':['W005']},{'OG1':[]},{'OG1':['W005','W005']},
                          {'OG1':[self.s['exterior']['side_window_walls'][0]]},False):
            selected=copy.deepcopy(self.s['exterior'])
            selected['side_window_walls_by_level']=additions
            with self.subTest(additions=additions),self.assertRaises(ValueError):
                exterior.validate(selected)
        selected=copy.deepcopy(self.s)
        selected['exterior']['side_window_walls_by_level']={'OG1':['W070']}
        with self.assertRaisesRegex(ValueError,'actual outer facade'):
            model.interfaces(selected,self.p)

    def test_secretary_end_window_opens_the_outer_wall_on_og3_only(self):
        groups=[group for group in self.d['exterior']['side_window_groups'] if group['wall']=='W001']
        self.assertEqual([(group['level_id'],group['target_body']) for group in groups],
                         [('OG3','OG3__Wall_W001')])
        plan=model.level_plan(self.s,'OG3')
        adjacent=[area['id'] for area in plan['areas'] if any(edge['wall']=='W001' for edge in area['boundary'])]
        self.assertEqual(adjacent,['Suite3_006AB'],'The window must lead outdoors, not into a neighboring room')
        walls={wall['id']:wall for wall in plan['walls']}
        entry=next(door for door in plan['openings'] if door['id']=='D3_006')
        end_x=[plan['vertices'][walls['W001'][key]][0] for key in ('start','end')]
        entry_x=[plan['vertices'][walls[entry['wall']][key]][0] for key in ('start','end')]
        self.assertLess(max(end_x),min(entry_x),'Window belongs at the far end away from the entrance')
        group=groups[0];operations=self.e['operations'];bodies={body['id']:body for body in self.e['bodies']}
        self.assertEqual(bodies[group['glass_body']]['role'],'concept_side_band_glass')
        self.assertEqual(bodies[group['frame_body']]['role'],'concept_side_window_frame')
        self.assertTrue(any(op['body']==group['target_body'] and op['action']=='cut'
                            and op['id']==group['id']+'_WallCut' for op in operations))
        self.assertTrue(any(probe['target_body']==group['target_body'] for probe in self.d['exterior']['window_probes']))
        baseline=copy.deepcopy(self.s)
        baseline['exterior']['side_window_walls_by_level']['OG3'].remove('W001')
        if not baseline['exterior']['side_window_walls_by_level']['OG3']:
            del baseline['exterior']['side_window_walls_by_level']['OG3']
        before=model.interfaces(baseline,self.p)['exterior']
        self.assertEqual([g for g in self.d['exterior']['side_window_groups'] if g['wall']!='W001'],
                         before['side_window_groups'])

    def test_entrance_flanks_are_opaque_and_side_bands_have_closed_gaps(self):
        ext=self.d['exterior'];bodies={b['id']:b for b in self.e['bodies']}
        for name in ['OG3__Wall_W102']:
            self.assertEqual(bodies[name]['appearance'],{'color':self.s['exterior']['concrete_color'],'opacity':1})
        self.assertTrue(ext['side_window_groups'])
        self.assertEqual({v['level_id'] for v in ext['side_window_groups']},{'EG','OG1','OG2','OG3'})
        self.assertTrue(all('W114' not in v['wall'] and 'W118' not in v['wall'] for v in ext['side_window_groups']))
        for group in ext['side_window_groups']:
            level=next(v for v in self.d['levels'] if v['id']==group['level_id'])
            self.assertGreater(group['z_bounds_mm'][0],level['z_mm'])
            self.assertLess(group['z_bounds_mm'][1],level['clear_top_mm'])
            self.assertIn(group['target_body'],ext['surface_overrides'])
        self.assertEqual(len(ext['window_probes']),len(ext['side_window_groups']))

    def test_only_entrance_flanks_above_grade_are_painted_red(self):
        bodies={b['id']:b for b in self.e['bodies']}
        for level in ['OG1','OG2','OG3']:
            for wall in ['W114','W118']:
                self.assertEqual(bodies[level+'__Wall_'+wall]['appearance'],{'color':self.s['exterior']['entrance_flank_color'],'opacity':1})
        self.assertEqual(self.s['exterior']['entrance_flank_color'],'#B65E52')
        self.assertTrue(any(v['color']==self.s['exterior']['entrance_flank_color'] for k,v in self.d['exterior']['surface_overrides'].items() if k.startswith('EG__')))
        self.assertFalse(any(v['color']==self.s['exterior']['entrance_flank_color'] for k,v in self.d['exterior']['surface_overrides'].items() if k.startswith('KG__')))
        for group in self.d['exterior']['side_window_groups']:
            self.assertEqual(bodies[group['target_body']]['appearance']['color'],self.s['exterior']['side_cladding_color'])

    def test_access_surfaces_are_thin_and_separate_from_lawn(self):
        ext=self.d['exterior']
        self.assertEqual({v['material'] for v in ext['site_regions']},{'sidewalk','driveway','entrance_apron','left_hardstanding'})
        self.assertEqual(len(ext['site_body_ids']),5)
        for region in ext['site_regions']:
            self.assertEqual(region['origin_mm'][2],-20)
            self.assertEqual(region['size_mm'][2],20)
        sidewalk=next(v for v in ext['site_regions'] if v['material']=='entrance_apron')
        driveway=next(v for v in ext['site_regions'] if v['material']=='driveway')
        self.assertAlmostEqual(sidewalk['origin_mm'][0]+sidewalk['size_mm'][0],driveway['origin_mm'][0])

    def test_paving_reaches_glass_and_left_side_entrance_with_road_beyond(self):
        ext=self.d['exterior'];regions={r['material']:r for r in ext['site_regions']}
        front=regions['entrance_apron'];road=regions['driveway'];side=regions['sidewalk']
        self.assertAlmostEqual(front['origin_mm'][0],ext['facade_plane_x_mm'])
        self.assertEqual(front['origin_mm'][1],road['origin_mm'][1])
        self.assertEqual(front['size_mm'][1],road['size_mm'][1])
        self.assertEqual(road['size_mm'][0],self.s['exterior']['road_width_mm'])
        self.assertEqual(side['entry_opening'],'D0_013_Exterior')
        self.assertTrue(side['points_mm'])
        self.assertEqual(side['facade_walls'][0],'W090')
        self.assertIn('W037',side['facade_walls'])
        self.assertEqual(side['facade_walls'][-1],'W102')

    def test_straight_front_bands_span_the_entire_terrain_crop(self):
        regions={r['material']:r for r in self.d['exterior']['site_regions']}
        lawn=next(o['shape'] for o in self.e['operations'] if o['id']=='Terrain_Lawn_Sheet')
        for name in ('entrance_apron','driveway'):
            region=regions[name]
            self.assertAlmostEqual(region['origin_mm'][1],lawn['origin'][1])
            self.assertAlmostEqual(region['origin_mm'][1]+region['size_mm'][1],lawn['origin'][1]+lawn['size'][1])
        cut=next(o['shape'] for o in self.e['operations'] if o['id']=='Site_FrontAccess_LawnCut')
        front=regions['entrance_apron'];road=regions['driveway']
        self.assertEqual(cut['origin'][:2],front['origin_mm'][:2])
        self.assertEqual(cut['size'][:2],[front['size_mm'][0]+road['size_mm'][0],front['size_mm'][1]])

    def test_left_context_is_hardstanding_without_a_lawn_buffer(self):
        regions={r['material']:r for r in self.d['exterior']['site_regions']};court=regions['left_hardstanding']
        self.assertLessEqual(court['origin_mm'][1],min(r['origin_mm'][1] for k,r in regions.items() if k!='left_hardstanding'))
        self.assertFalse(court['boundary_measured'])
        self.assertEqual(next(b for b in self.e['bodies'] if b['id']==court['body'])['appearance']['color'],self.s['exterior']['road_color'])
        self.assertTrue(any(o['body']=='Terrain_Lawn' and o['id']=='Site_LeftHardstanding_LawnCut' for o in self.e['operations']))

    def test_invalid_or_invented_contract_values_are_rejected(self):
        for key,value in [('bay_count',True),('glass_opacity',1),('frame_mm',0),('guard_bar_fractions',[.5,.5]),('door_color','wood'),('left_hardstanding_end_fraction',True)]:
            s=copy.deepcopy(self.s['exterior']);s[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):exterior.validate(s)
        s=copy.deepcopy(self.s);s['exterior']['front_wall']='Invented'
        with self.assertRaises(ValueError):model.validate(s)

if __name__=='__main__':unittest.main()
