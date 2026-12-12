//! Dukaan Kavach ledger: tamper-evident records of policies, triggers and payouts.
//! Stores hashes and amounts only; no tokens, no funds, no personal data.
use anchor_lang::prelude::*;

declare_id!("2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ");

#[program]
pub mod kavach_ledger {
    use super::*;

    pub fn initialize(ctx: Context<Initialize>, authority: Pubkey) -> Result<()> {
        let c = &mut ctx.accounts.config;
        c.authority = authority;
        c.bump = ctx.bumps.config;
        Ok(())
    }

    pub fn anchor_policy(
        ctx: Context<AnchorPolicy>,
        policy_id: [u8; 16],
        terms_hash: [u8; 32],
        daily_cover_paise: u64,
        start_ts: i64,
        end_ts: i64,
    ) -> Result<()> {
        require!(start_ts < end_ts, KavachError::BadWindow);
        let p = &mut ctx.accounts.policy;
        p.policy_id = policy_id;
        p.terms_hash = terms_hash;
        p.daily_cover_paise = daily_cover_paise;
        p.start_ts = start_ts;
        p.end_ts = end_ts;
        p.recorded_at = Clock::get()?.unix_timestamp;
        p.bump = ctx.bumps.policy;
        emit!(PolicyAnchored { policy_id, terms_hash, daily_cover_paise });
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    pub fn record_trigger(
        ctx: Context<RecordTrigger>,
        trigger_id: [u8; 16],
        ward: [u8; 8],
        peril: u8,
        mode: u8,
        index_value_milli: i64,
        threshold_milli: i64,
        area_loss_ratio_bps: u16,
        evidence_hash: [u8; 32],
        model_version: [u8; 16],
    ) -> Result<()> {
        require!(area_loss_ratio_bps <= 10_000, KavachError::BadRatio);
        let t = &mut ctx.accounts.trigger;
        t.trigger_id = trigger_id;
        t.ward = ward;
        t.peril = peril;
        t.mode = mode;
        t.index_value_milli = index_value_milli;
        t.threshold_milli = threshold_milli;
        t.area_loss_ratio_bps = area_loss_ratio_bps;
        t.evidence_hash = evidence_hash;
        t.model_version = model_version;
        t.recorded_at = Clock::get()?.unix_timestamp;
        t.bump = ctx.bumps.trigger;
        emit!(TriggerRecorded { trigger_id, ward, peril, area_loss_ratio_bps, evidence_hash });
        Ok(())
    }

    pub fn record_payout(
        ctx: Context<RecordPayout>,
        payout_id: [u8; 16],
        amount_paise: u64,
        calc_hash: [u8; 32],
    ) -> Result<()> {
        require!(
            amount_paise <= ctx.accounts.policy.daily_cover_paise,
            KavachError::ExceedsCover
        );
        let p = &mut ctx.accounts.payout;
        p.payout_id = payout_id;
        p.policy = ctx.accounts.policy.key();
        p.trigger = ctx.accounts.trigger.key();
        p.amount_paise = amount_paise;
        p.calc_hash = calc_hash;
        p.recorded_at = Clock::get()?.unix_timestamp;
        p.bump = ctx.bumps.payout;
        emit!(PayoutRecorded { payout_id, amount_paise, calc_hash });
        Ok(())
    }
}

// ---------------------------------------------------------------- accounts

#[derive(Accounts)]
pub struct Initialize<'info> {
    #[account(init, payer = payer, space = 8 + Config::INIT_SPACE, seeds = [b"config"], bump)]
    pub config: Account<'info, Config>,
    #[account(mut)]
    pub payer: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(policy_id: [u8; 16])]
pub struct AnchorPolicy<'info> {
    #[account(seeds = [b"config"], bump = config.bump, has_one = authority)]
    pub config: Account<'info, Config>,
    #[account(init, payer = authority, space = 8 + PolicyAnchor::INIT_SPACE,
              seeds = [b"policy", policy_id.as_ref()], bump)]
    pub policy: Account<'info, PolicyAnchor>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(trigger_id: [u8; 16])]
pub struct RecordTrigger<'info> {
    #[account(seeds = [b"config"], bump = config.bump, has_one = authority)]
    pub config: Account<'info, Config>,
    #[account(init, payer = authority, space = 8 + TriggerRecord::INIT_SPACE,
              seeds = [b"trigger", trigger_id.as_ref()], bump)]
    pub trigger: Account<'info, TriggerRecord>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(payout_id: [u8; 16])]
pub struct RecordPayout<'info> {
    #[account(seeds = [b"config"], bump = config.bump, has_one = authority)]
    pub config: Account<'info, Config>,
    #[account(seeds = [b"policy", policy.policy_id.as_ref()], bump = policy.bump)]
    pub policy: Account<'info, PolicyAnchor>,
    #[account(seeds = [b"trigger", trigger.trigger_id.as_ref()], bump = trigger.bump)]
    pub trigger: Account<'info, TriggerRecord>,
    #[account(init, payer = authority, space = 8 + PayoutRecord::INIT_SPACE,
              seeds = [b"payout", payout_id.as_ref()], bump)]
    pub payout: Account<'info, PayoutRecord>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub system_program: Program<'info, System>,
}

// ---------------------------------------------------------------- state

#[account]
#[derive(InitSpace)]
pub struct Config {
    pub authority: Pubkey,
    pub bump: u8,
}

#[account]
#[derive(InitSpace)]
pub struct PolicyAnchor {
    pub policy_id: [u8; 16],
    pub terms_hash: [u8; 32],
    pub daily_cover_paise: u64,
    pub start_ts: i64,
    pub end_ts: i64,
    pub recorded_at: i64,
    pub bump: u8,
}

#[account]
#[derive(InitSpace)]
pub struct TriggerRecord {
    pub trigger_id: [u8; 16],
    pub ward: [u8; 8],
    pub peril: u8,
    pub mode: u8,
    pub index_value_milli: i64,
    pub threshold_milli: i64,
    pub area_loss_ratio_bps: u16,
    pub evidence_hash: [u8; 32],
    pub model_version: [u8; 16],
    pub recorded_at: i64,
    pub bump: u8,
}

#[account]
#[derive(InitSpace)]
pub struct PayoutRecord {
    pub payout_id: [u8; 16],
    pub policy: Pubkey,
    pub trigger: Pubkey,
    pub amount_paise: u64,
    pub calc_hash: [u8; 32],
    pub recorded_at: i64,
    pub bump: u8,
}

// ---------------------------------------------------------------- events & errors

#[event]
pub struct PolicyAnchored {
    pub policy_id: [u8; 16],
    pub terms_hash: [u8; 32],
    pub daily_cover_paise: u64,
}

#[event]
pub struct TriggerRecorded {
    pub trigger_id: [u8; 16],
    pub ward: [u8; 8],
    pub peril: u8,
    pub area_loss_ratio_bps: u16,
    pub evidence_hash: [u8; 32],
}

#[event]
pub struct PayoutRecorded {
    pub payout_id: [u8; 16],
    pub amount_paise: u64,
    pub calc_hash: [u8; 32],
}

#[error_code]
pub enum KavachError {
    #[msg("start_ts must be before end_ts")]
    BadWindow,
    #[msg("area loss ratio must be <= 10000 bps")]
    BadRatio,
    #[msg("payout exceeds the policy's daily cover")]
    ExceedsCover,
}
