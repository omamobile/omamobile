# SPDX-License-Identifier: MIT
import env  # noqa: F401  (paths and sys.path first)
import unittest
from sms_codec import (
    NANP_MCC, NANP_SERVICE_CODE_MCC, pack7, unpack7, submit, deliver, received_pdu, number,
)

class CodecTests(unittest.TestCase):
    def test_known_gsm_vector_and_extensions(self):
        self.assertEqual(pack7([104,101,108,108,111]),(5,bytes.fromhex('e8329bfd06')))
        self.assertEqual(unpack7(bytes.fromhex('e8329bfd06'),5),'hello')
        self.assertEqual(unpack7(pack7([27,101,27,20])[1],4),'€^')

    def test_long_text_headers_and_unicode_character_boundaries(self):
        for text in ('a'*161,'^'*81,'🙂'*40):
            parts=submit('+12025550123',text)
            self.assertEqual(len(parts),2)
            contents=[]
            for i,pdu in enumerate(parts):
                self.assertEqual(pdu[0],0x41)
                address_size=(pdu[2]+1)//2
                dcs=pdu[5+address_size]; length=pdu[6+address_size]; data=pdu[7+address_size:]
                self.assertEqual(data[:3],bytes([5,0,3]))
                self.assertEqual(data[4:6],bytes([2,i+1]))
                self.assertLessEqual(len(data),140)
                contents.append(unpack7(data,length,7) if dcs==0 else data[6:].decode('utf-16-be'))
            self.assertEqual(''.join(contents),text)

    def test_delivery_known_text_and_timestamp(self):
        # SMS-DELIVER, international sender, default alphabet, 2026-09-29 UTC.
        pdu=bytes.fromhex('000b912120550521f300006290922143650005e8329bfd06')
        sms=deliver(pdu)
        self.assertEqual(received_pdu(bytes.fromhex('07912120550521f3')+pdu),sms)
        self.assertEqual(sms['number'],'+12025550123')
        self.assertEqual(sms['text'],'hello')
        self.assertTrue(sms['timestamp'].startswith('2026-09-29'))
        with self.assertRaises(ValueError): deliver(pdu[:-1])

    def test_wap_push_keeps_its_bytes_and_port(self):
        # 8-bit SMS-DELIVER with ports 2948/9200 and part 1 of 2 in its header.
        body=bytes.fromhex('01060403be81ea')
        header=bytes.fromhex('0b05040b8423f0000307' '0201')
        pdu=bytes.fromhex('440b912120550521f3000462909221436500')+bytes([len(header)+len(body)])+header+body
        sms=deliver(pdu)
        self.assertEqual((sms['port'],sms['data'],sms['concat'],sms['text']),(2948,body,(7,2,1),''))
        other=deliver(pdu.replace(bytes.fromhex('0b84'),bytes.fromhex('1584')))
        self.assertEqual((other['data'],other['port']),(b'',0x1584))
        self.assertIn('cannot display',other['text'])

    def test_number_and_special_service_rejection(self):
        self.assertTrue(NANP_SERVICE_CODE_MCC.issubset(NANP_MCC))
        # NANP (+1) rewrite applies across the full NANP list, including Caribbean NANP countries.
        self.assertEqual(number('(202) 555-0123', voice=True, home_mcc='310'), '+12025550123')
        self.assertEqual(number('1-202-555-0123', voice=True, home_mcc='302'), '+12025550123')
        self.assertEqual(number('(202) 555-0123', home_mcc='310'), '+12025550123')
        self.assertEqual(number('(246) 555-0123', voice=True, home_mcc='342'), '+12465550123')
        self.assertEqual(number('1-284-555-0123', voice=True, home_mcc='348'), '+12845550123')
        self.assertEqual(number('(868) 555-0123', home_mcc='374'), '+18685550123')

        # Non-NANP or unknown home networks keep 10/11-digit local numbers intact.
        self.assertEqual(number('9876543210', voice=True, home_mcc='404'), '9876543210')
        self.assertEqual(number('9876543210', home_mcc='404'), '9876543210')
        self.assertEqual(number('13812345678', voice=True, home_mcc='460'), '13812345678')
        self.assertEqual(number('13812345678', home_mcc=''), '13812345678')

        # Named short codes and voicemail code pass on US, Canada, and US-territory home SIMs.
        for mcc in ('302', '310', '330', '332', '534', '535', '544'):
            for code in ('211', '311', '411', '511', '611', '711', '811', '988', '*86'):
                self.assertEqual(number(code, voice=True, home_mcc=mcc), code)

        # Other NANP countries stay blocked for service codes (Barbados uses 211/311/511,
        # British Virgin Islands 311, and Trinidad and Tobago 811 for emergencies).
        for mcc, code in (
            ('342', '211'),
            ('342', '311'),
            ('342', '511'),
            ('342', '988'),
            ('342', '*86'),
            ('348', '311'),
            ('374', '811'),
            ('338', '211'),
        ):
            with self.assertRaises(ValueError):
                number(code, voice=True, home_mcc=mcc)

        # 7+ digit local numbers and international prefixes pass everywhere.
        for raw, expected in (
            ('555-1234', '5551234'),
            ('011 44 20 7946 0958', '011442079460958'),
            ('00 44 20 7946 0958', '00442079460958'),
            ('020 7946 0958', '02079460958'),
            ('090-1234-5678', '09012345678'),
            ('0412 345 678', '0412345678'),
        ):
            self.assertEqual(number(raw, voice=True), expected)
            self.assertEqual(number(raw, voice=True, home_mcc='310'), expected)

        # Emergency numbers are refused with an emergency-specific message.
        for value in ('911', '+911', '112', '+112', '999', '+999', '000', '110', '118', '119', '08'):
            with self.assertRaisesRegex(ValueError, 'Emergency calling'):
                number(value, voice=True)
            with self.assertRaisesRegex(ValueError, 'Emergency calling'):
                number(value, voice=True, home_mcc='310')

        # 3-to-6-digit numbers and star codes stay refused on non-NANP/unknown SIMs
        # (including international emergency numbers like NZ 111 and India 100-102, 108),
        # and unlisted short/star codes stay refused on NANP SIMs too.
        for mcc, value in (
            ('530', '111'),
            ('404', '100'),
            ('404', '101'),
            ('404', '102'),
            ('404', '108'),
            ('404', '988'),
            ('404', '711'),
            ('404', '*86'),
            ('404', '123456'),
            ('', '988'),
            ('', '*86'),
            ('310', '111'),
            ('310', '100'),
            ('310', '123456'),
            ('310', '*67'),
        ):
            with self.assertRaises(ValueError):
                number(value, voice=True, home_mcc=mcc)

        # CLIR (#31#), post-dial extensions (,/;), USSD, and malformed numbers are refused
        # without blaming emergency calling.
        for value in ('*123#', '#31#', '#31#(202) 555-0123', '#31#9876543210',
                      '555-123-4567,,1234', '555-123-4567;1234', '12', '+12',
                      '+0000', '+02079460958', 'abc', '555-123-4567,,', '١٢٣٤٥٦٧٨٩٠'):
            with self.assertRaises(ValueError) as ctx:
                number(value, voice=True, home_mcc='310')
            self.assertNotIn('emergency', str(ctx.exception).lower())
        with self.assertRaises(ValueError):
            number('+000')
        with self.assertRaises(ValueError):
            number('+911')
