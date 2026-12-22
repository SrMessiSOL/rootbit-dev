// ABI vault business-logic replay; local VM only.
use litesvm::LiteSVM;
use solana_account::Account;
use solana_address::Address;
use solana_instruction::{AccountMeta as Meta, Instruction};
use solana_instruction_error::InstructionError;
use solana_keypair::Keypair;
use solana_signer::Signer;
use solana_transaction::Transaction;
use solana_transaction_error::TransactionError;

fn account(owner: Address, data: Vec<u8>) -> Account {
    Account { owner, data, lamports: 10_000_000, rent_epoch: u64::MAX, ..Default::default() }
}

// Entry mutations use a fresh VM per trial and preserve normal signature verification.
fn entry_trials(elf: &[u8]) {
    for case in 0..=12 {
        let mut vm = LiteSVM::new();
        let pid = Address::from([42; 32]);
        vm.add_program(pid, elf).unwrap();
        let payer = Keypair::new();
        let authority = Keypair::new();
        let delegate = Keypair::new();
        let vault = Address::new_unique();
        let mint = Address::new_unique();
        let extra = Address::new_unique();
        for key in [payer.pubkey(), authority.pubkey(), delegate.pubkey()] {
            vm.airdrop(&key, 1_000_000_000).unwrap();
        }
        for key in [mint, extra] {
            vm.set_account(key, account(Address::default(), vec![])).unwrap();
        }
        let owner = [66u8; 32];
        let mut initial = 100u64.to_le_bytes().to_vec();
        initial.push(0);
        initial.extend(owner);
        if case == 7 { initial.pop(); }
        if case == 8 { initial.push(0); }
        vm.set_account(vault, account(if case == 5 { Address::default() } else { pid }, initial.clone())).unwrap();
        let mut metas = vec![Meta::new(authority.pubkey(), true), Meta::new_readonly(delegate.pubkey(), true), Meta::new(vault, false), Meta::new_readonly(mint, false)];
        match case {
            1 => metas[0].is_signer = false,
            2 => metas[1].is_signer = false,
            3 => metas[0].is_writable = false,
            4 => metas[2].is_writable = false,
            6 => metas[3].pubkey = authority.pubkey(),
            11 => { metas.pop(); },
            12 => metas.push(Meta::new_readonly(extra, false)),
            _ => {}
        }
        let mut data = 1u64.to_le_bytes().to_vec();
        data.push(0);
        data.extend(owner);
        if case == 9 { data.pop(); }
        if case == 10 { data.push(0); }
        let ix = Instruction { program_id: pid, accounts: metas, data };
        let mut signers = vec![&payer];
        if case != 1 { signers.push(&authority); }
        if case != 2 { signers.push(&delegate); }
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &signers, vm.latest_blockhash());
        let result = vm.send_transaction(tx);
        let actual = vm.get_account(&vault).unwrap().data;
        println!("E{case:02}: {result:?}");
        if result.is_err() {
            assert_eq!(actual, initial, "E{case:02}: failure changed vault");
        } else {
            let mut expected = initial;
            expected[..8].copy_from_slice(&99u64.to_le_bytes());
            assert_eq!(actual, expected, "E{case:02}: unexpected state");
        }
        if case == 0 { assert!(result.is_ok(), "control failed"); }
        if matches!(case, 1..=7 | 9 | 11) {
            assert!(result.is_err(), "E{case:02}: unexpected acceptance");
        }
    }
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    assert_eq!(args.len(), 3, "usage: abi_vault ELF VECTORS.csv");
    let elf = std::fs::read(&args[1]).unwrap();
    if args[2] == "--entry" { entry_trials(&elf); return; }
    let vectors = std::fs::read_to_string(&args[2]).unwrap();
    let mut count = 0;
    for line in vectors.lines() {
        let fields: Vec<_> = line.split(',').collect();
        assert_eq!(fields.len(), 6);
        let id = fields[0];
        let amount: u64 = fields[1].parse().unwrap();
        let balance: u64 = fields[2].parse().unwrap();
        let matches: bool = fields[3].parse().unwrap();
        let error: u32 = fields[4].parse().unwrap();
        let after: u64 = fields[5].parse().unwrap();
        let mut vm = LiteSVM::new();
        let pid = Address::from([42; 32]);
        vm.add_program(pid, &elf).unwrap();
        let payer = Keypair::new();
        let authority = Keypair::new();
        let delegate = Keypair::new();
        let vault = Address::new_unique();
        let mint = Address::new_unique();
        vm.airdrop(&payer.pubkey(), 1_000_000_000).unwrap();
        vm.airdrop(&authority.pubkey(), 10_000_000).unwrap();
        vm.airdrop(&delegate.pubkey(), 10_000_000).unwrap();
        vm.set_account(mint, account(Address::default(), vec![])).unwrap();
        let owner = [66u8; 32];
        let holder = if matches { owner } else { [67u8; 32] };
        let mut initial = balance.to_le_bytes().to_vec();
        initial.push(0);
        initial.extend(holder);
        vm.set_account(vault, account(pid, initial.clone())).unwrap();
        let mut data = amount.to_le_bytes().to_vec();
        data.push(0);
        data.extend(owner);
        let ix = Instruction {
            program_id: pid,
            accounts: vec![Meta::new(authority.pubkey(), true), Meta::new_readonly(delegate.pubkey(), true), Meta::new(vault, false), Meta::new_readonly(mint, false)],
            data,
        };
        let tx = Transaction::new_signed_with_payer(&[ix], Some(&payer.pubkey()), &[&payer, &authority, &delegate], vm.latest_blockhash());
        let result = vm.send_transaction(tx);
        let mut expected = initial.clone();
        if error == 0 {
            result.unwrap_or_else(|e| panic!("{id}: {e:?}"));
            expected[..8].copy_from_slice(&after.to_le_bytes());
        } else {
            let failure = result.expect_err("expected custom failure");
            assert_eq!(failure.err, TransactionError::InstructionError(0, InstructionError::Custom(error)), "{id}");
            assert_eq!(after, balance, "{id}: inconsistent failure vector");
        }
        assert_eq!(vm.get_account(&vault).unwrap().data, expected, "{id}: full vault data");
        println!("{id}: passed");
        count += 1;
    }
    assert_eq!(count, 11);
}
