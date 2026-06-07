import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from parser.xml_parser import BoomiXMLParser
from parser.process_linker import ProcessLinker
import glob

files = sorted(glob.glob('inputs/xmls/*.xml'))
p = BoomiXMLParser()
procs = [p.parse_file(f) for f in files]
h = ProcessLinker().link(procs)
m = h.main_process

print('Branch to_shapes:')
for s in m.shapes:
    if s.shape_type == 'branch':
        for dp in s.to_shapes:
            print('  path', dp.get('identifier'), '->', dp.get('toShape'))

print()
print('ProcessCall to_shapes:')
for s in m.shapes:
    if s.shape_type == 'processcall':
        outs = [dp.get('toShape') for dp in s.to_shapes]
        print(' ', s.name, '->', outs)