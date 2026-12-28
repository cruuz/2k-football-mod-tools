"""Retail scorebug and team-logo identities. Metadata only, no disc payloads.

Names are the UTF-16 TXTR keys used by FUN_000449e0 (type TXTR).
Asset codes are distinct from roster ids: LV=20, HOU=37.
Palettes are copied from docs/scorebug_svg/teams.json; logos retain their retail era.
"""

from functools import lru_cache

RESOURCES = {'score_buga': {'outer': 346,
                'outer_id': 11965036,
                'chunk': 53,
                'pack_offset': 110351440,
                'span_size': 2432,
                'span_sha256': 'b17fe5ddc714bc2f508e38cbff5143d86828e9bca4748011dd54200624583b21',
                'decoded_sha256': '3504993fc814f33afc3f37e32707a6e270c53c2b86dea6abe6def2e7219fae1b',
                'name': 'score_buga',
                'width': 64,
                'height': 64,
                'format_name': 'P8'},
 'espn1': {'outer': 346,
           'outer_id': 11965036,
           'chunk': 31,
           'pack_offset': 110140624,
           'span_size': 2352,
           'span_sha256': 'b071be81adbfa652e5b5ed0629aae18d7be33cb37bb105e278dfe5e7af3fcd99',
           'decoded_sha256': '7dc4e67203a846bf9bace8f0b034ad6d9591136304e4ec7c8c0ba4cffcd7e4e8',
           'name': 'espn1',
           'width': 128,
           'height': 128,
           'format_name': 'DXT1'},
 'nflShield1': {'outer': 346,
                'outer_id': 11965036,
                'chunk': 32,
                'pack_offset': 110142976,
                'span_size': 8512,
                'span_sha256': '1ada0a78f821457972a85c343b8b8c32bd295a1ddf1b3876d66a685f175eb069',
                'decoded_sha256': 'c8f69b7058852b44768a11c8adc12107fb4b0e547bb306977a808575cb1914fd',
                'name': 'nflShield1',
                'width': 256,
                'height': 256,
                'format_name': 'DXT1'},
 'shield_espn': {'outer': 346,
                 'outer_id': 11965036,
                 'chunk': 26,
                 'pack_offset': 110125136,
                 'span_size': 5952,
                 'span_sha256': '4517f5602ebab791e0d54e5f5bc8c3881e4f31addf5afe7f869c3b7c2f2cb1c7',
                 'decoded_sha256': 'f8cc8bb93f024dce63a710b3040888d051e33e8378ec8e8694452a609357d952',
                 'name': 'shield_espn',
                 'width': 128,
                 'height': 64,
                 'format_name': 'P8'},
 'score_bug': {'outer': 346,
               'outer_id': 11965036,
               'chunk': 78,
               'pack_offset': 110486272,
               'span_size': 4832,
               'span_sha256': 'afa1481f7ce356c2cfb95cbeccebc18af183f6aa4ba13cd2981247a3619a8476',
               'decoded_sha256': 'fc22e6caab35bc0f0b61d3a1014de9dfa0acfa6b8228fccf014f5ce0a17d1735'}}

TEAM_LOGOS = {'ARI': {'outer': 24,
         'outer_id': 4145851365,
         'chunk': 0,
         'pack_offset': 15939584,
         'span_size': 11968,
         'span_sha256': 'ba9e20704d87babda9cb1b378e6b825a0b9d539aa829199ed866fef061cba217',
         'decoded_sha256': 'dd07ea0d6d8d15bccba8455bb4d8d8fe2d04f1c14f38a8993314d12fa4cb99ab',
         'name': '00_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '00',
         'roster_id': 7,
         'primary': '#97233F',
         'secondary': '#000000'},
 'ATL': {'outer': 25,
         'outer_id': 417251547,
         'chunk': 0,
         'pack_offset': 16039936,
         'span_size': 10368,
         'span_sha256': '060f65cbb773910f99d2f675f64f9fa825c13fc68577277986e78730d51822e4',
         'decoded_sha256': '3b21bcf1ad05a7c543250957e6f169f994055a9b7c3d06c8075dd9477fbee18d',
         'name': '01_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '01',
         'roster_id': 14,
         'primary': '#A71930',
         'secondary': '#000000'},
 'BAL': {'outer': 26,
         'outer_id': 4092165080,
         'chunk': 0,
         'pack_offset': 16136192,
         'span_size': 12432,
         'span_sha256': '712e682896dbb08438c287983969fa494f3834d38021501c79960400d1a3fde1',
         'decoded_sha256': '6b6f38cc73b9b8adf46daf371eb19caccace189bd49a0b3721f31863edffc0e6',
         'name': '02_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '02',
         'roster_id': 24,
         'primary': '#241773',
         'secondary': '#000000'},
 'BUF': {'outer': 27,
         'outer_id': 472584422,
         'chunk': 0,
         'pack_offset': 16236544,
         'span_size': 12752,
         'span_sha256': '5568f3dff35199fcc99ce4a85d3519dfa0eccb1e0bea85c126a3d8585124d917',
         'decoded_sha256': '96d49259dcd3e5ba9f55b0503e734e7ed5b8db1dcebc2286fb1c629714c6d330',
         'name': '03_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '03',
         'roster_id': 3,
         'primary': '#00338D',
         'secondary': '#C60C30'},
 'CAR': {'outer': 28,
         'outer_id': 4277603231,
         'chunk': 0,
         'pack_offset': 16334848,
         'span_size': 11568,
         'span_sha256': 'fd4ad097f8f0c88e3ca54f2a473deb126cea52641b599c8978d20740761b3432',
         'decoded_sha256': '8b04936083b53a14d427c0591c6b05dcc16666c9dd1dbebd49c1d9f28a21c8f4',
         'name': '04_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '04',
         'roster_id': 20,
         'primary': '#0085CA',
         'secondary': '#101820'},
 'CHI': {'outer': 29,
         'outer_id': 288710817,
         'chunk': 0,
         'pack_offset': 16433152,
         'span_size': 9824,
         'span_sha256': '4c4c41267db94a2d45edc77eaf9f45f2e038db1904dc3f83e41e903dfa5fb817',
         'decoded_sha256': 'c0ba592e83411daa250252fcaccccc7e196f8479f54d8346bcacdc26ef296fce',
         'name': '05_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '05',
         'roster_id': 1,
         'primary': '#0B162A',
         'secondary': '#C83803'},
 'CIN': {'outer': 30,
         'outer_id': 4194491298,
         'chunk': 0,
         'pack_offset': 16531456,
         'span_size': 18352,
         'span_sha256': '9897a5ffd296a2e81a44f781f55d28a946ac4f4d56e23a32e0f85b885e589e86',
         'decoded_sha256': 'bbd62a2e8e613669d3eff1b8b1ea6d432eafdfcd09b14253dd43119fbb8cee49',
         'name': '06_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '06',
         'roster_id': 2,
         'primary': '#FB4F14',
         'secondary': '#000000'},
 'DAL': {'outer': 31,
         'outer_id': 364949660,
         'chunk': 0,
         'pack_offset': 16640000,
         'span_size': 13152,
         'span_sha256': 'a6d6a390e2bb7586b69b2704d2c7751849eed446f4e23682253b47079181aa8a',
         'decoded_sha256': '0cb696fc7f6b53c8be75e24d98b7e5d40ac50ce1f8d501702b9f1e2591a1f1ba',
         'name': '07_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '07',
         'roster_id': 11,
         'primary': '#003594',
         'secondary': '#869397'},
 'DEN': {'outer': 32,
         'outer_id': 3838569233,
         'chunk': 0,
         'pack_offset': 16740352,
         'span_size': 11760,
         'span_sha256': 'aa69d667a8f46d7431776dd5dd1b9888d95330ed8b03df7b47e13395bac03168',
         'decoded_sha256': '2a6d23a42966276352a8532061156c1401eb832561ab08e020a7dfa54d68e9af',
         'name': '08_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '08',
         'roster_id': 4,
         'primary': '#FB4F14',
         'secondary': '#002244'},
 'DET': {'outer': 33,
         'outer_id': 185172015,
         'chunk': 0,
         'pack_offset': 16838656,
         'span_size': 13264,
         'span_sha256': 'e98e6964ef870ae9afd651e36f7bd1fc3f7616d47ba3cfd411e84a5c6bbd9267',
         'decoded_sha256': 'c60eea8456efff817bb57e080cbcbf7d95582145e1e164bd7d3e22fda9cc7d8a',
         'name': '09_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '09',
         'roster_id': 18,
         'primary': '#0076B6',
         'secondary': '#B0B7BC'},
 'GB': {'outer': 34,
        'outer_id': 1824122762,
        'chunk': 0,
        'pack_offset': 16936960,
        'span_size': 10576,
        'span_sha256': '61835665a75c0cffd427451e994b95a1aa3c008b7169304f70142529f851e976',
        'decoded_sha256': '9e32ba6710eccedf3a0a9b3451ad1485947bf6dfa37cd52dd8af698277e96fa7',
        'name': '10_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '10',
        'roster_id': 19,
        'primary': '#203731',
        'secondary': '#FFB612'},
 'IND': {'outer': 35,
         'outer_id': 2205912244,
         'chunk': 0,
         'pack_offset': 17031168,
         'span_size': 10880,
         'span_sha256': '887e2a591c097fcf4eaea510b7ea2bbd088f323b3c256eb55ddc08eb248c3fc0',
         'decoded_sha256': 'ee58a36e9f36b8837a87085444ca2c26d779a818fb01548cdfd4fc654ac9b4b4',
         'name': '11_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '11',
         'roster_id': 10,
         'primary': '#002C5F',
         'secondary': '#A2AAAD'},
 'JAX': {'outer': 36,
         'outer_id': 1749825463,
         'chunk': 0,
         'pack_offset': 17127424,
         'span_size': 18448,
         'span_sha256': 'afd470079920c75e3a238e364adeb4c3af2c8534b70aa574b75a45ad478cfd7c',
         'decoded_sha256': '5505cd05f276b9c9a08b7aecc6a909d985680d35c04844b237dd339202e6d8aa',
         'name': '12_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '12',
         'roster_id': 16,
         'primary': '#006778',
         'secondary': '#D7A22A'},
 'KC': {'outer': 37,
        'outer_id': 2274253961,
        'chunk': 0,
        'pack_offset': 17233920,
        'span_size': 13664,
        'span_sha256': '4b4a78740219937ab10f024e782cdc35dc73f4a7951c2182f008bf8442727923',
        'decoded_sha256': '556be81af5ec8b8b78c827edab3f6971e2a16e8b5294bb1f11873d4790426f06',
        'name': '13_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '13',
        'roster_id': 9,
        'primary': '#E31837',
        'secondary': '#FFB81C'},
 'MIA': {'outer': 38,
         'outer_id': 1699891184,
         'chunk': 0,
         'pack_offset': 17334272,
         'span_size': 18784,
         'span_sha256': '0e59120ec9a965d3ce23593dadb4bc9f1f169f120018d3bacfef69a64086b3cd',
         'decoded_sha256': '0079e1c7c460985618e1f7f45ccb1a12ff7924a1ed3c7207f98a2e45789eacb4',
         'name': '14_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '14',
         'roster_id': 12,
         'primary': '#008E97',
         'secondary': '#FC4C02'},
 'MIN': {'outer': 39,
         'outer_id': 2324704462,
         'chunk': 0,
         'pack_offset': 17440768,
         'span_size': 19632,
         'span_sha256': 'da5c5e9cffc4ac263c75f023f5e93fd45522246631a669936eeb491d6cdb8c45',
         'decoded_sha256': '3c94f12898183b9afeb2b17006b49aa7c3df62c9bcf524180bd7e6fcff43e787',
         'name': '15_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '15',
         'roster_id': 31,
         'primary': '#4F2683',
         'secondary': '#FFC62F'},
 'NE': {'outer': 40,
        'outer_id': 1638373325,
        'chunk': 0,
        'pack_offset': 17547264,
        'span_size': 8688,
        'span_sha256': '09d139314bb508002a56c77b5b991a4208080eacddae5233f83112742398bdd0',
        'decoded_sha256': '17d1f3ba48727c88695c22aa45a76526a2afcfdfb65e1540ef579ca0583650cb',
        'name': '16_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '16',
        'roster_id': 21,
        'primary': '#002244',
        'secondary': '#C60C30'},
 'NO': {'outer': 41,
        'outer_id': 2389048563,
        'chunk': 0,
        'pack_offset': 17641472,
        'span_size': 14240,
        'span_sha256': 'c4867c1f8dd800dd95dc33fc9dd1c24b23dae83ece78729328fdffb1e517ac84',
        'decoded_sha256': '0018c432c0591c061c183ccb26a8d289b180845e0647ea0908e9978f70a3b72e',
        'name': '17_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '17',
        'roster_id': 26,
        'primary': '#D3BC8D',
        'secondary': '#101820'},
 'NYG': {'outer': 42,
         'outer_id': 2137958270,
         'chunk': 0,
         'pack_offset': 17743872,
         'span_size': 7344,
         'span_sha256': '63f48587fb336136c2606e17420b9afca6a380c75ff071bde3eef0db3f8af93a',
         'decoded_sha256': 'c35235f7c479172d4d09c5080e77e132558916b6b603484409dcd8f30d7809ae',
         'name': '18_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '18',
         'roster_id': 15,
         'primary': '#0B2265',
         'secondary': '#A71930'},
 'NYJ': {'outer': 43,
         'outer_id': 2427243584,
         'chunk': 0,
         'pack_offset': 17836032,
         'span_size': 12096,
         'span_sha256': '4679c986e82f264bfec961364ba51231facdff3d6711d87b6d7f0e204cbc8d19',
         'decoded_sha256': '53926954054c5fc695b8c317dd35fd6171ed4114af946eedc281920443ecdcbf',
         'name': '19_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '19',
         'roster_id': 17,
         'primary': '#125740',
         'secondary': '#000000'},
 'LV': {'outer': 44,
        'outer_id': 455554426,
        'chunk': 0,
        'pack_offset': 17934336,
        'span_size': 14736,
        'span_sha256': 'bb7e2ca4d69ef7c3e71d8633a5b25eef5b7f74be642865381a49cfb89afbc63f',
        'decoded_sha256': '7d182239adffdbf37728c77b845ce217f60ec3462d07210bade7952b37a22107',
        'name': '20_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '20',
        'roster_id': 22,
        'primary': '#000000',
        'secondary': '#A5ACAF'},
 'PHI': {'outer': 45,
         'outer_id': 4108672580,
         'chunk': 0,
         'pack_offset': 18040832,
         'span_size': 17760,
         'span_sha256': '84ab53015ab7c0197996530ae6778221019c5007b4c118baa5a6a063633c71bd',
         'decoded_sha256': '191c7f29ba89149dcd47b7105c0b7d537da9db2972b509e95d684dde4e7160cf',
         'name': '21_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '21',
         'roster_id': 13,
         'primary': '#004C54',
         'secondary': '#A5ACAF'},
 'PIT': {'outer': 46,
         'outer_id': 533914951,
         'chunk': 0,
         'pack_offset': 18145280,
         'span_size': 10480,
         'span_sha256': '7f27d62838d04b6221b48c7fd8206e602871c6ad842ee0bdc67d42389b6ddeea',
         'decoded_sha256': 'a2b57c08ad117eec4544519991e72e1277866a3151673bef7284724009c0f99e',
         'name': '22_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '22',
         'roster_id': 28,
         'primary': '#101820',
         'secondary': '#FFB612'},
 'LAR': {'outer': 47,
         'outer_id': 4027616889,
         'chunk': 0,
         'pack_offset': 18241536,
         'span_size': 14432,
         'span_sha256': 'f34ba90269552e64b0d4325e7b9461b30c72beade7c5a7a879dc6fd95511074b',
         'decoded_sha256': 'ec54365642bf7f009800e2350935460b0107fa922f1a046361ee231355cea51e',
         'name': '23_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '23',
         'roster_id': 23,
         'primary': '#003594',
         'secondary': '#FFD100'},
 'LAC': {'outer': 48,
         'outer_id': 315397376,
         'chunk': 0,
         'pack_offset': 18343936,
         'span_size': 16592,
         'span_sha256': '85080521b4d47bca908dc6e07ddb7d79a7892065a9591bd9803bec3e65ad1bb6',
         'decoded_sha256': '2eaa74957b253e7bda3e0bb665bd168f4888bbacf93f2cd008b05d9b2e9ecc7f',
         'name': '24_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '24',
         'roster_id': 8,
         'primary': '#0080C6',
         'secondary': '#FFC20E'},
 'SF': {'outer': 49,
        'outer_id': 4245618238,
        'chunk': 0,
        'pack_offset': 18450432,
        'span_size': 14768,
        'span_sha256': '9c411080c1001f0f6cc003bbcc433156453b60c6df2c7a4e53ff70d9f77cee85',
        'decoded_sha256': '8061b40a314ead7fb4d86782afd574491a094f830d5f78f559f078f8a44fa694',
        'name': '25_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '25',
        'roster_id': 0,
        'primary': '#AA0000',
        'secondary': '#B3995D'},
 'SEA': {'outer': 50,
         'outer_id': 372852029,
         'chunk': 0,
         'pack_offset': 18552832,
         'span_size': 8016,
         'span_sha256': '2b801336d6088139a27e902a3f8548af037d66883f4c67bf7c61ce0de48ded98',
         'decoded_sha256': 'c54626a8e5cfe680cc96f5e8cfdfc77af95c0bebb256ac1829d19e733a3aa539',
         'name': '26_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '26',
         'roster_id': 27,
         'primary': '#002244',
         'secondary': '#69BE28'},
 'TB': {'outer': 51,
        'outer_id': 4193988099,
        'chunk': 0,
        'pack_offset': 18649088,
        'span_size': 20608,
        'span_sha256': 'e6d7a486baf2dca48c37a254807a15d24374e7d5b4a3c3f974b47a76141739b9',
        'decoded_sha256': 'aa2ec1f9fad10cd70f53e267408278e6d3fc47688e3f46f823af985c08c1ee46',
        'name': '27_teamlogo_00_h0',
        'width': 256,
        'height': 256,
        'format_name': 'P8',
        'asset_code': '27',
        'roster_id': 6,
        'primary': '#D50A0A',
        'secondary': '#34302B'},
 'TEN': {'outer': 52,
         'outer_id': 149976462,
         'chunk': 0,
         'pack_offset': 18759680,
         'span_size': 14624,
         'span_sha256': '5ec3d1babde8cb5f9f2f73a8158354fe7558908da45ed979dcf3256ff32c5199',
         'decoded_sha256': 'e44ab9d1612281868ce3adf60396bc3805c6a35ffee69bf5a202533f13cb2e7a',
         'name': '28_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '28',
         'roster_id': 30,
         'primary': '#0C2340',
         'secondary': '#4B92DB'},
 'WAS': {'outer': 53,
         'outer_id': 3878821552,
         'chunk': 0,
         'pack_offset': 18860032,
         'span_size': 21040,
         'span_sha256': '00a7f07682f5046165b9050d26f080effe34ec9f9642bb622ee3443e0b2c8c58',
         'decoded_sha256': 'ca989b4be598f9da3bbb9ac2278ae9bdb1aa7dfa54247b688f9da748f6c022c4',
         'name': '29_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '29',
         'roster_id': 25,
         'primary': '#5A1414',
         'secondary': '#FFB612'},
 'CLE': {'outer': 54,
         'outer_id': 2156034325,
         'chunk': 0,
         'pack_offset': 18968576,
         'span_size': 14800,
         'span_sha256': '86ca90f3c4c7cfff362af7a9801ef7bc25b5494894ff3840d87b9f8b12a51418',
         'decoded_sha256': '366b999c0b8cace06fffc5b43e0093f9bf65f30b48e72f0fe2b786e9a43fe108',
         'name': '30_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '30',
         'roster_id': 5,
         'primary': '#311D00',
         'secondary': '#FF3C00'},
 'HOU': {'outer': 60,
         'outer_id': 1650352748,
         'chunk': 0,
         'pack_offset': 19605504,
         'span_size': 14736,
         'span_sha256': 'a7dfcb5709ce1453254ace8610cac688358006de16cf18f590f9ce2582328ea9',
         'decoded_sha256': 'd4b5eb05d6844295a081e20f11c55f654b44f7886ab072b48db54ba64ed76f85',
         'name': '37_teamlogo_00_h0',
         'width': 256,
         'height': 256,
         'format_name': 'P8',
         'asset_code': '37',
         'roster_id': 29,
         'primary': '#03202F',
         'secondary': '#A71930'}}

TEMPLATE_PATCHED_SHA256 = {'score_bug': '8bf58e95bdc4ddbfe627ee705165f7a639d5ba033dc3d6c9732f622ef3e364f2', 'score_buga': 'a208b56329eec1dc285dfc8f04dcf66883b62d502c549ed70583d2fb7b0b1609'}
PATCHED_SHA256 = {'score_bug': '79a21efa2da2040e6d0a16af48c7522ee19ed153921249b3f83265ff78fd7239', 'score_buga': 'b3cfeda34bdaf312d112bcd2e97ba40b8d5f550b7d180f972cbf0026dab43c68'}

XBE_GUARDS = [(1032608, 89, '087132e1b01db50d2ab03c33faa583c44217fd8de4e2813c85640985f535719e', 'material binding'), (1037040, 294, '7c7e00839242a825fa4d3c361dec3d4da4bec327735f107599872ddf59e3444e', 'score rotation'), (1031728, 33, 'da040c2ad99c4a69867d6256db6ddf1c2c72be543a13cd430f10d4e743216935', 'play clock formatter'), (1030928, 128, '769ae0697334bb1cb70488d0168b78cc7534a0b18c341038d7366d5f3586703f', 'play clock getter'), (15123512, 12, '4a6e38fe0b26705ade04d6bc08bc6a849124472d666b960aacdb30b3c4e53d8e', 'play clock format suffix')]

XBE_GUARDS += [(1032208, 386, 'cf9082b794a40e3f908bbffe6c7cb7b87c5d8c549311e43b1366e1a45d8e28be', 'scorebug identity and clocks'), (200480, 39, '33a60401ccf4bb0b29d35c6d6d872bcb2bad2f43f110b7d17e1f2e807c0666d3', 'native uppercase'), (1031856, 343, '53a3e0b0eca96fb0bc2a9ae803a258160abe9630d756c06bcbd321c043fd7b73', 'ball-on formatter')]
from .nfl2k5_scorebar_v3 import GUARDS as _SCOREBAR_V3_GUARDS
XBE_GUARDS += _SCOREBAR_V3_GUARDS


LEGACY_DIGITAL_FONT = {'chunk': 46,
 'decoded_sha256': '93734b3fc608965e9ad2b10b7762c5cb97b7cc18d7a36bad5a80e9ebcdd97293',
 'format_name': 'P8',
 'height': 128,
 'name': 'digital_font',
 'outer': 3,
 'outer_id': 2397695725,
 'pack_offset': 1092464,
 'span_sha256': 'fdfac95dae8920078b4ac3a9f02e00864868c285b1cdde8a18fbcaa71b2139b3',
 'span_size': 2752,
 'width': 128}

# Runtime resource collection. Pixel data is derived from the user's retail disc.
# These are ordinary native TXTR resources in the same HUD outer as score_bug.
RUNTIME_VERSION = "scorebug-runtime-v4-scoped-fonts"
from . import nfl2k5_scorebug_fonts as scoped_fonts
HUD_OUTER_INDEX, HUD_START, HUD_SIZE = 346, 109895680, 2977184
RUNTIME_TEXTURE_COUNT, RUNTIME_TEXTURE_SPAN = 264, 5280
RUNTIME_APPEND_SIZE = RUNTIME_TEXTURE_COUNT * RUNTIME_TEXTURE_SPAN + scoped_fonts.APPEND_SIZE
RUNTIME_GROWTH = ((HUD_SIZE + RUNTIME_APPEND_SIZE + 2047) // 2048 - (HUD_SIZE + 2047) // 2048) * 2048
# Filled by the reproducible compiler; no game bytes are distributed.
RUNTIME_PINS = {'index': '1b4c2af593e2b61d42b5afc3ad9c67433eee2af4fc16920f8a1538640c956b10', 'hud_before': '2c23410c05c1ec266c3176b8b201f9a48b4a45ac148110ca569e5df25984e7c8', 'hud_after': '9d3ca52d13a06de19fcdb27f122756ba67d23fc945c8efd0ba8308934b232fed', 'appendix': '846864649a3b2309c476edb55fc9b14a912e062548d1a2abf474a8e3acf44063'}


def runtime_panel_name(asset_code, side, count):
    if asset_code not in {r["asset_code"] for r in TEAM_LOGOS.values()} | {"--"}:
        raise ValueError("unknown panel identity")
    if side not in ("home", "away") or type(count) is not int or not 0 <= count <= 3:
        raise ValueError("invalid panel side or timeout count")
    return f"sb{asset_code}{side[0]}{count}"


def runtime_panel(template, image, name, *, indexed=None, size=(128, 32)):
    """128x32 (or 64x64) swizzled P8, native 128-byte system buffer and 5120-byte video.

    The existing quantizer/swizzler produce the pixels. Uncompressed wrappers
    avoid adding any VC-LZ overlap/scratch requirement to the grown collection.
    """
    import struct
    from . import nfl2k5_scorebug_ingame as r
    import nfl_tset_png_import as palettes
    decoded = r.pinned(template, RESOURCES["score_buga"])
    system = bytearray(decoded[:128])
    encoded_name = (name + "\0").encode("utf-16le")
    width, height = size
    if len(encoded_name) > 24 or image.size != size or size not in ((128, 32), (64, 64)):
        raise ValueError("invalid runtime texture dimensions/name")
    system[32:56] = encoded_name.ljust(24, b"\0")
    # 2D, P8, 1 mip: the 128x32 word or the template's own 64x64 word.
    struct.pack_into("<I", system, 56 + 12, 0x05710B29 if size == (128, 32) else 0x06610B29)
    if indexed is None:
        palette, levels, _ = palettes.quantize_levels([palettes.MipLevel(0, width, height, image.tobytes())], 128)
        indices = levels[0]
    else:
        palette, indices = indexed
        if len(indices) != 4096 or not 1 <= len(palette) <= 256 or max(indices) >= len(palette):
            raise ValueError("invalid shared runtime panel palette")
    video = r.tx.swizzle_2d(indices, width, height, 1) + palettes.palette_bytes(palette)
    body = bytes(system) + video
    header = struct.pack("<4s7I", b"TXTR", len(body), 128, len(video), 0, 0, 0, 0)
    result = header + body
    chunk, roundtrip, _ = r.decode(result)
    tex = r.tx.parse_texture(roundtrip, chunk)
    if len(result) != RUNTIME_TEXTURE_SPAN or roundtrip != body or (tex.width, tex.height, tex.name) != (width, height, name):
        raise ValueError("runtime native TXTR round trip failed")
    return result


def logo_fit_for(team, logo_fit=None):
    """The layout's logo fit for one team: the measured per-team value where a broadcast still exists, else the default."""
    spec = logo_fit or {}
    fit = dict(spec.get("default", {}))
    fit.update(spec.get("by_team", {}).get(team, {}))
    return fit


def retail_team_mark(pack, team):
    """The disc's own retail team logo as an RGBA image (pinned to the retail span; ValueError when it is not retail).

    b81 W4: the shipped broadcast marks are the 2026 identities (Washington's is the Commanders W), so a kept
    Washington takes the Redskins mark from the disc itself rather than from a repository picture.
    """
    from . import nfl2k5_scorebug_ingame as r
    record = TEAM_LOGOS[team]
    span = bytes(pack[record["pack_offset"]:record["pack_offset"] + record["span_size"]])
    return r.texture_image(span, record)


def mnf_panel_span(template, team, side, *, plate_tints=None, logo_fit=None, wing_tints=None, logo_image=None, panel_image=None):
    """Shared native logo TXTR with plate/wing ARGB in unused name padding.

    ``logo_image`` replaces the team's shipped broadcast mark (see ``retail_team_mark``); ``panel_image`` is a finished
    64x64 cell (nfl2k5_scorebug_sprite.mark_panel), used as it is."""
    from . import nfl2k5_scorebug_exact as exact
    code = "--" if team is None else TEAM_LOGOS[team]["asset_code"]
    from . import nfl2k5_scorebug_assets as assets
    span=bytearray(assets.texture_chunk(runtime_panel_name(code, "home", 0), panel_image if panel_image is not None else exact.mnf_panel(team, "home", fit=logo_fit_for(team, logo_fit), logo_image=logo_image), template, colours=256, alpha_aware=True)[0])
    # The six-character name ends at body+46. These two aligned padding words
    # precede the descriptor at +56; neither changes the name or a loader field.
    plate=0xff3a3f48 if team is None else exact.plate_argb(team)
    if team in (plate_tints or {}):
        plate=0xff000000 | int(plate_tints[team][1:],16)
    wing=0xff4a4e58 if team is None else exact.wing_table()[int(code)]
    if team in (wing_tints or {}):wing=0xff000000 | int(wing_tints[team][1:],16)
    import struct
    struct.pack_into("<II",span,32+48,plate,wing)
    return bytes(span)


# b81-seamen: classic teams' own panels. The
# engine names one by the team's identity (tools/scorebug_sprite/runtime.c logo(): identity 230 -> "sbSEh0"), never by
# art code, because the Seamen ride the Dolphins' code 14. The mark is the Seamen's traced anchor
# (data/nfl2k5_scorebug_mnf/logos/seamen.png, tools/b77/ss2_scorebug.py). Its plate and wing words are the franchise's
# (accents() gives a historic team its franchise's row, so the bar's colours stay the Dolphins' aqua, close to the
# Seamen's teal).
CLASSIC_PANELS = {"SE": {"logo": "SEAMEN", "identity": 230, "franchise": "MIA"}}


def classic_panel_span(template, key, *, plate_tints=None, logo_fit=None, wing_tints=None, panel_image=None):
    """The classic team ``key``'s panel (``sb<key>h0``), as mnf_panel_span lays out a team's."""
    from . import nfl2k5_scorebug_exact as exact
    from . import nfl2k5_scorebug_assets as assets
    import struct
    row = CLASSIC_PANELS[key]
    franchise = row["franchise"]
    image = panel_image if panel_image is not None else exact.mnf_panel(row["logo"], "home", fit=logo_fit_for(row["logo"], logo_fit))
    if image.getchannel("A").getbbox() is None:
        raise ValueError(f"the {row['logo'].title()} scorebug mark is missing")
    span = bytearray(assets.texture_chunk(f"sb{key}h0", image, template, colours=256, alpha_aware=True)[0])
    plate = exact.plate_argb(franchise)
    if franchise in (plate_tints or {}):
        plate = 0xff000000 | int(plate_tints[franchise][1:], 16)
    wing = exact.wing_table()[int(TEAM_LOGOS[franchise]["asset_code"])]
    if franchise in (wing_tints or {}):
        wing = 0xff000000 | int(wing_tints[franchise][1:], 16)
    struct.pack_into("<II", span, 32 + 48, plate, wing)
    return bytes(span)


MNF_ATLAS_SPAN_SIZE = 132256
MNF_LOGO_SPAN_SIZE = 5280
MNF_NEUTRAL_SPAN_SIZE = 2208


def mnf_atlas_span(template):
    from . import nfl2k5_scorebug_assets as assets, nfl2k5_scorebug_exact as exact
    return assets.texture_chunk("score_buga", exact.atlas_mnf(), template)[0]



def panel_states(span, team, side, *, keep_washington=False):
    """Yield four source images, 0..3 actual remaining timeout dashes."""
    from . import nfl2k5_scorebug_exact as exact
    # All artwork and provenance are identical across these four variants.
    # The opaque dashes can be repainted without resampling the logo/gradient.
    base = exact.panel(span, team, side, timeouts=0, keep_washington=keep_washington)
    for count in range(4):
        yield exact._panel_timeouts(base.copy(), side, count)


@lru_cache(maxsize=66)
def _compiled_panels(template, span, team, side, keep_washington=False):
    """At most 1.4 MB of encoded panels; preflight and write reuse exact bytes."""
    import nfl_tset_png_import as palettes
    code = "--" if team is None else TEAM_LOGOS[team]["asset_code"]
    images = tuple(panel_states(span, team, side, keep_washington=keep_washington))
    # A timeout changes only the dash texels. Quantizing each state separately
    # made unrelated logo/gradient pixels shimmer when the count changed.
    palette, levels, _ = palettes.quantize_levels(
        [palettes.MipLevel(count, 128, 32, image.tobytes()) for count, image in enumerate(images)], 128)
    return tuple(runtime_panel(template, image, runtime_panel_name(code, side, count),
                               indexed=(palette, levels[count]))
                 for count, image in enumerate(images))


READ_BLOCK = 1024 * 1024
PROBES = ("transport", "hooks", "resources", "neutral", "pair", "full", "mnf", "sprite")
MNF_VERSION = 'scorebug-mnf-2026-v4'
# The in-place ESPN digit restyle of FONT4/FONT8 (outer 3, loaded at boot) is held back until it is
# witnessed: a 2026-09-15 emulator boot with it applied stalled in the intro movie. Set
# NFL2K5_MNF_FONTS=1 to include it in a build; status() follows the same switch.
import os as _os
RESTYLE_FONTS = _os.environ.get("NFL2K5_MNF_FONTS", "0") == "1"


def probe_has_hooks(probe):
    probe_codes(probe)  # validate before selecting a mutation path
    return probe not in ("transport", "resources")


class PackView:
    """A descriptor-backed extent or a composition of bounded extents.

    The descriptor belongs to the caller and must outlive the view. Deliberately
    no buffer protocol: converting an entire pack to bytes is never necessary.
    """
    def __init__(self, size, read):
        self.size, self.read = size, read

    @classmethod
    def from_fd(cls, fd, offset, size):
        from . import platform_compat as io
        return cls(size, lambda n, at: io.pread(fd, n, offset + at))

    def __len__(self):
        return self.size

    def __getitem__(self, key):
        if not isinstance(key, slice) or key.step not in (None, 1):
            raise ValueError("pack access requires a contiguous bounded slice")
        start, end, _ = key.indices(self.size)
        if end - start > 8 * READ_BLOCK:
            raise ValueError("whole-pack read refused; iterate bounded blocks")
        data = self.read(max(0, end - start), start)
        if len(data) != max(0, end - start):
            raise ValueError("short scorebug pack read")
        return data


def pack_blocks(pack):
    for at in range(0, len(pack), READ_BLOCK):
        yield pack[at:at + READ_BLOCK]


def pack_digest(pack):
    import hashlib
    result = hashlib.sha256()
    for block in pack_blocks(pack):
        result.update(block)
    return result.hexdigest()


def join_views(parts):
    """Each part is (source, start, length); only an index and one HUD are owned."""
    size = sum(n for _, _, n in parts)
    def read(n, at):
        result = []
        for source, start, length in parts:
            if at >= length:
                at -= length
                continue
            take = min(n, length - at)
            result.append(source[start + at:start + at + take])
            n -= take
            at = 0
            if not n:
                break
        return b"".join(result)
    return PackView(size, read)


def probe_codes(probe):
    if probe not in PROBES:
        raise ValueError("unknown scorebug runtime probe")
    if probe in ("transport", "hooks"):
        return set()
    if probe == "neutral":
        return {"--"}
    if probe == "pair":
        return {"--", TEAM_LOGOS["TB"]["asset_code"], TEAM_LOGOS["NE"]["asset_code"]}
    return {"--"} | {v["asset_code"] for v in TEAM_LOGOS.values()}


# The ESPN clock font: one FONT resource appended to the HUD collection and bound by the
# owner at setup (quarter, game clock, play clock). Built deterministically from the retail
# font4 span and the broadcast glyph sheet; the size and digest are pinned.
CLOCK_FONT_DONOR = 3
CLOCK_FONT_SPAN_SIZE = 107200
CLOCK_FONT_SHA256 = '487057d8626f0aaf9f37e21bc3360fa93337210fa8674fdb3056e645f28df091'


def clock_font_spans(pack):
    """The two appended FONT spans for the mnf collection (deterministic: retail font4 donor + the glyph sheet)."""
    from . import nfl2k5_scorebug_mnf_font as mnf_font, nfl2k5_scorebug_fonts as fonts
    donor = fonts.source_spans(pack)[CLOCK_FONT_DONOR]
    clock, _ = mnf_font.clock_font(donor)
    quarter, _ = mnf_font.clock_font(donor, name=mnf_font.QUARTER_FONT_NAME, scale=mnf_font.QUARTER_FONT_SCALE)
    if len(clock) + len(quarter) != CLOCK_FONT_SPAN_SIZE:
        raise ValueError("clock font span sizes changed")
    return clock, quarter


def clock_font_span(pack):
    return b"".join(clock_font_spans(pack))




def probe_sizes(probe, *, sprite_folder=None):
    if probe == "sprite":
        from .nfl2k5_scorebug_sprite import probe_sizes as sizes
        return sizes(sprite_folder)
    if probe == "mnf":
        # One logo per team and one neutral, two private fonts and the painted atlas.
        count = len(probe_codes(probe))
        appendix = (count-1) * MNF_LOGO_SPAN_SIZE + MNF_NEUTRAL_SPAN_SIZE + CLOCK_FONT_SPAN_SIZE + MNF_ATLAS_SPAN_SIZE
        growth = ((HUD_SIZE + appendix + 2047) // 2048 - (HUD_SIZE + 2047) // 2048) * 2048
        return count, appendix, growth
    count = len(probe_codes(probe)) * 8
    appendix = count * RUNTIME_TEXTURE_SPAN + (scoped_fonts.APPEND_SIZE if count else 0)
    growth = ((HUD_SIZE + appendix + 2047) // 2048 - (HUD_SIZE + 2047) // 2048) * 2048
    return count, appendix, growth


def compile_runtime_collection(pack, *, probe="full", sprite_folder=None, widescreen=False, watermark="auto",
                               keep_washington=False):
    """Pure bounded pack-0 compiler, retaining all unrelated bytes and entries.

    Insert at the end of outer 346, expand its existing index entry and pack 0,
    and move later virtual offsets by the same sector count. Other packs do not
    move physically. The old outer's chunks keep their offsets and wrappers.
    """
    if probe == "sprite":
        from .nfl2k5_scorebug_sprite import compile_collection
        return compile_collection(pack,sprite_folder,widescreen,watermark,keep_washington=keep_washington)
    if keep_washington:
        # The diagnostic probes' appendix digests are pinned to the Commanders panels; only the shipped sprite
        # collection can carry the retail Redskins mark.
        raise ValueError("Keep Washington Redskins is supported by the sprite scorebug only (probe 'sprite')")
    import struct
    from . import nfl2k5_scorebug_ingame as r
    import nfl_outer as outer
    texture_count, append_size, growth = probe_sizes(probe)
    state = runtime_pack_status(pack, probe=probe)
    if state == "applied":
        return pack, {"status": "already_applied", "changed_bytes": 0, "growth": 0}
    if state != "retail":
        raise ValueError("foreign/mixed scorebug collection; rebuild from retail resources")
    inputs = {n: pack[v["pack_offset"]:v["pack_offset"] + v["span_size"]] for n, v in RESOURCES.items()}
    from . import nfl2k5_scorebug_exact as exact
    patches = {"score_bug": r.stage_binding_scene(inputs["score_bug"], runtime=True)[0],
               "score_buga": r.encode_atlas(inputs["score_buga"], exact.atlas(live_timeouts=False))[0]}
    panels, receipts = [], []
    for team, record in [(None, {"asset_code": "--"})] + sorted(TEAM_LOGOS.items()):
        if record["asset_code"] not in probe_codes(probe):
            continue
        span = b"" if team is None else pack[record["pack_offset"]:record["pack_offset"] + record["span_size"]]
        for side in (("home",) if probe == "mnf" else ("home", "away")):
            if probe == "mnf":
                data = mnf_panel_span(inputs["score_buga"], team, side)
                name = runtime_panel_name(record["asset_code"], side, 0)
                receipts.append(dict(name=name, team=team, side=side, timeouts=0, size=len(data), sha256=r.digest(data)))
                panels.append(data)
                continue
            for count, data in enumerate(_compiled_panels(inputs["score_buga"], span, team, side)):
                name = runtime_panel_name(record["asset_code"], side, count)
                receipts.append(dict(name=name, team=team, side=side, timeouts=count, size=len(data), sha256=r.digest(data)))
                panels.append(data)
    if probe == "mnf":
        from . import nfl2k5_scorebug_mnf_font as mnf_font
        font_spans = clock_font_spans(pack)
        font_names = (mnf_font.CLOCK_FONT_NAME, mnf_font.QUARTER_FONT_NAME)
        if CLOCK_FONT_SHA256 is not None and r.digest(b"".join(font_spans)) != CLOCK_FONT_SHA256:
            raise ValueError("clock font bytes changed")
    else:
        font_spans = scoped_fonts.compile_collection(pack) if texture_count else ()
        font_names = scoped_fonts.NAMES
        if tuple(map(len, font_spans)) != (scoped_fonts.SPAN_SIZES if texture_count else ()):
            raise ValueError("private scorebug FONT resource sizes changed")
    receipts += [dict(name=name, kind="FONT", size=len(data), sha256=r.digest(data))
                 for name, data in zip(font_names, font_spans)]
    atlas_spans = [mnf_atlas_span(inputs["score_buga"])] if probe == "mnf" else []
    receipts += [dict(name="score_buga",kind="TXTR",size=len(data),sha256=r.digest(data)) for data in atlas_spans]
    appendix = b"".join((*panels, *font_spans, *atlas_spans))
    if len(appendix) != append_size:
        raise ValueError("runtime texture collection size changed")
    end = HUD_START + HUD_SIZE
    aligned_end = outer.align_up(end)
    new_end = outer.align_up(end + len(appendix))
    hud = bytearray(pack[HUD_START:end])
    for name, data in patches.items():
        start = RESOURCES[name]["pack_offset"] - HUD_START
        hud[start:start + len(data)] = data
    entries = struct.unpack("<I", pack[:4])[0]
    table = bytearray(pack[:outer.HEADER_SIZE + entries * 12])
    struct.pack_into("<I", table, 12, (len(pack) + growth) // 2048)
    struct.pack_into("<I", table, outer.HEADER_SIZE + HUD_OUTER_INDEX * 12 + 4, HUD_SIZE + len(appendix))
    for i in range(HUD_OUTER_INDEX + 1, entries):
        at = outer.HEADER_SIZE + i * 12 + 8
        old = struct.unpack_from("<I", table, at)[0]
        struct.pack_into("<I", table, at, old + growth // 2048)
    tail = appendix + bytes(new_end - end - len(appendix))
    middle = [(pack, len(table), HUD_START - len(table))]
    font_receipts = []
    if probe == "mnf" and RESTYLE_FONTS:
        # The ESPN digits ride in the two retail HUD fonts (outer 3, fixed spans).
        from . import nfl2k5_scorebug_mnf_font as mnf_font
        middle, cursor = [], len(table)
        for slot in sorted(mnf_font.FONTS):
            at, size = mnf_font.pack_offset(slot), mnf_font.span_size(slot)
            new_span, font_receipt = mnf_font.apply(pack[at:at + size], slot)
            font_receipts.append(font_receipt)
            middle.append((pack, cursor, at - cursor))
            middle.append((new_span, 0, size))
            cursor = at + size
        middle.append((pack, cursor, HUD_START - cursor))
    result = join_views(((table, 0, len(table)), *middle,
                         (hud, 0, len(hud)), (tail, 0, len(tail)),
                         (pack, aligned_end, len(pack) - aligned_end)))
    if runtime_pack_status(result, probe=probe) != "applied":
        raise ValueError("runtime collection postcondition failed")
    return result, dict(status="applied", version=MNF_VERSION if probe == "mnf" else RUNTIME_VERSION,
                        experimental=True, runtime_witnessed=False, fonts=font_receipts,
                        probe=probe, texture_count=texture_count, font_count=len(font_spans),
                        native_heap_bytes=texture_count * 5376 + (132352 - 3072 if probe == "mnf" else 0) + (sum((len(span) + 127) // 128 * 128 for span in font_spans) if probe == "mnf" else (scoped_fonts.HEAP_BYTES if font_spans else 0)),
                        growth=len(result)-len(pack), sha256_before=pack_digest(pack), sha256_after=pack_digest(result),
                        outer_index=HUD_OUTER_INDEX, outer_size_before=HUD_SIZE,
                        outer_size_after=HUD_SIZE+append_size, resources=receipts,
                        scene_sha256=r.digest(patches["score_bug"]), atlas_sha256=r.digest(patches["score_buga"]),
                        appendix_sha256=r.digest(appendix),
                        transport="sector insertion in pack 0; all later index offsets move equally")


def runtime_pack_status(pack, *, probe="full", sprite_folder=None, keep_washington=None):
    """``keep_washington``: None accepts either Washington panel (inspection); a bool requires that one (sprite probe)."""
    if probe == "sprite":
        from .nfl2k5_scorebug_sprite import pack_status
        return pack_status(pack,sprite_folder,keep_washington=keep_washington)
    import struct
    from . import nfl2k5_scorebug_ingame as r
    import nfl_outer as outer
    try:
        _, append_size, growth = probe_sizes(probe)
        hud = pack[HUD_START:HUD_START + HUD_SIZE]
        grown = r.digest(hud) == RUNTIME_PINS["hud_after"]
        if len(pack) != (r.PACK_SIZE + growth if grown else r.PACK_SIZE):
            return "foreign"
        count, reserved, packs = struct.unpack("<III", pack[:12])
        if count != 4323 or reserved != 0 or not 1 <= packs <= 36:
            return "foreign"
        table = bytearray(pack[:outer.HEADER_SIZE + count * 12])
        if grown:
            struct.pack_into("<I", table, 12, r.PACK_SIZE // 2048)
            struct.pack_into("<I", table, outer.HEADER_SIZE + HUD_OUTER_INDEX * 12 + 4, HUD_SIZE)
            for i in range(HUD_OUTER_INDEX + 1, count):
                at = outer.HEADER_SIZE + i * 12 + 8
                old = struct.unpack_from("<I", table, at)[0]
                struct.pack_into("<I", table, at, old - growth // 2048)
        if r.digest(table) != RUNTIME_PINS["index"]:
            return "foreign"
        # Check real grown header fields BEFORE normalization, not just its inverse.
        if struct.unpack("<I", pack[12:16])[0] * 2048 != len(pack):
            return "foreign"
        at = outer.HEADER_SIZE + HUD_OUTER_INDEX * 12
        if struct.unpack("<III", pack[at:at + 12]) != (11965036, HUD_SIZE + (append_size if grown else 0), HUD_START // 2048):
            return "foreign"
        expected = "hud_after" if grown else "hud_before"
        if r.digest(hud) != RUNTIME_PINS[expected]:
            return "foreign"
        if grown:
            end = HUD_START + HUD_SIZE
            pin = RUNTIME_PINS["appendix"] if probe in ("resources", "full") else PROBE_APPEND_PINS[probe]
            if r.digest(pack[end:end + append_size]) != pin:
                return "foreign"
            if any(pack[end + append_size:outer.align_up(end + append_size)]):
                return "foreign"
        if probe == "mnf" and RESTYLE_FONTS:
            from . import nfl2k5_scorebug_mnf_font as mnf_font
            wanted = "applied" if grown else "retail"
            for slot in mnf_font.FONTS:
                at, size = mnf_font.pack_offset(slot), mnf_font.span_size(slot)
                if mnf_font.status(pack[at:at + size], slot) != wanted:
                    return "foreign"
        return "applied" if grown else "retail"
    except (ValueError, KeyError, IndexError, struct.error):
        return "foreign"


# Reproducible subsets of the full collection. Pair includes both orientations
# of TB and NE plus neutral fallbacks, so changing ends does not change assets.
PROBE_APPEND_PINS = {'transport': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'hooks': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'neutral': 'e38a25fae3acb5fdd3ae5ddcb91798e047e1be27e862f319452ee176b6cb61fa', 'pair': '8c7da0308c4b96d66f124ec5c83939ac0376fac623ca76b777d67be0b1cfd515', 'mnf': 'dce968c3999bdab1ee18c27ff81e841fab29fc660c93e72351d1c403bd20bb54'}

# Native ABI bodies, normalized only for independently recognized scorebug fields/hooks.
# SB3 guards cover whole shared formatter spans so normalization remains atomic.
RUNTIME_ABI_GUARDS = [(1035472, 407, 'fae55450eb58f087e0e31b50636342c39d7b7df70361fae6b2ccda6e2fedfa60'), (1035888, 1466, 'fadbe0384fccb436be4f0fe52514aa9e38c543288a471ffc6b44e9ffde365b2f'), (1034688, 780, 'bdc0d7cda462c37ec5546944605fe12141a83c798965b78ebe5abe8467d379df'), (1031280, 73, '1fea8eb67ed1d7df96e85562ec8d79075736ed4d10e5cfbe18f1b7be05c01e60'), (281056, 104, '710fd5ba9fd2a147042dd4c5f133cc2a8d36dcdc10b47417d17ec65df9b46191'), (279504, 770, '1caaf5b258e1849435c7ed69dbc970f9ce5f265415c4dadecee3bef94dc8d6b3'), (199744, 37, 'dd3d52cc45c43dc86d8db7220d777346237b324dd9a00dce35c9de3362bbfdee'), (277792, 136, '03233a25e1afc3ef91892233872e5b9cf29404be7b250dbf17a62db248949d9f'), (282016, 20, '0ee1f6425e946ec6d8dd4aeae08c6ae211e9de4ba09f9648a75f052d1c6bed6e'), (216560, 108, 'f84f040777759d3417fb8bee34ab8e046cf40255e18c467530417ae504aad29c'), (216080, 267, '69266ee656258cc0c7c3f770b0a650452d18c4c84251088bb204fbecb3afa2fe'), (754112, 58, '13cd2011501c1d9567889a32898a944b6cd7dee7769062e7ad57a0994614c674'), (0xfc050, 64, '94cfde6571218798be1dc76175e94aa85cc4e5f242bf7145fb7a371a8b4ced3c'), (0xfc090, 112, 'fc3b9eee826a7d2445621e620686069a3838228621d9e5a979bda117e6d2cc96'), (400464, 6, 'b47138018b9b2ec278b17d759b0d8e54f0c9c5c9181510e9d3716d37aa74d6a4'), (400480, 6, '7d1ab1e0e220598d0dfeec086c9327bcec8699bc836f0ee2d3930a8e3d500e9b'), (1031584, 9, '5e68b2fc2391d42f537a7a352387790a5c46114bbe4f2197a6293a5a9a6f1b63'), (1034192, 446, '61eb66a3851ced7740b600c9b2ec8dc32c1fcfdb6c980ae7995b78407b23390a'), (15124024, 24, '9385e4da55d331aa5b8649841a9206ccd44b267e2a05abb359cb178b7d862f67'), (15124276, 24, 'c9ce8e336a66c1f198ee4f2a11052c232675558077c0f6e328e689d5bd52aee2')]

TEMPLATE_SCENE_SHA256 = '77dcbe4639c8cd35468aee28cd36cfc023b0bcf226572477a367d56d0ff00c24'
STATIC_SCENE_SHA256 = '2893ff446b433dc47816b05a671d3ac56f8be5fa677b1224c6acb7276e9b64f8'
RUNTIME_SCENE_SHA256 = '672d87a553faa5a1d5bc0484b591e5a28c4ff97c164f160ed8b37534b40249be'
